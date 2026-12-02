"""GitHub: login OAuth 2.0 e indexar 5 ficheiros com os termos da pesquisa.   Responsável: Elemento A

Fluxo OAuth 2.0 (authorization code), feito à mão com requests (o enunciado pede para não
usar bibliotecas que escondam os detalhes):
  1. /github/login     -> redireciona o browser para o GitHub (client_id, redirect_uri, state)
  2. GitHub            -> o utilizador aceita e o GitHub volta a /github/callback?code=...&state=...
  3. /github/callback  -> troca o code por um access_token (POST ao GitHub, com o client_secret)
  4. /github/index     -> GET /search/code com o token; os 5 primeiros URLs vão para a Gateway
"""
import html
import secrets
from urllib.parse import quote

import grpc
import requests
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from web.services import gateway, github_api
from web.views import templates

router = APIRouter(prefix="/github")

# nomes dos cookies (todos httponly: o JavaScript da página não os consegue ler)
COOKIE_STATE = "gh_state"   # state do pedido OAuth em curso (dura 10 min)
COOKIE_NEXT = "gh_next"     # página para onde voltar depois do login
COOKIE_TOKEN = "gh_token"   # access_token do GitHub (cookie de sessão: some ao fechar o browser)


# só caminhos deste site
def _local(path):
    # evita "open redirect" para outro domínio
    return path if path.startswith("/") and not path.startswith("//") else "/"


# ---- Elemento A: OAuth 2.0 ----
# manda o browser ao GitHub
@router.get("/login")
def login(request: Request, next: str = "/"):
    # 1. state aleatório: no callback confirmamos que é o mesmo, para garantir que o
    #    regresso do GitHub vem de um login que ESTE browser começou (proteção CSRF)
    state = secrets.token_urlsafe(16)
    resp = RedirectResponse(github_api.authorize_url(state), status_code=302)
    resp.set_cookie(COOKIE_STATE, state, max_age=600, httponly=True, samesite="lax")
    resp.set_cookie(COOKIE_NEXT, _local(next), max_age=600, httponly=True, samesite="lax")
    return resp


# o GitHub volta aqui
@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    # 2. o GitHub volta aqui com ?code=...&state=... (ou ?error=access_denied se o utilizador recusou)
    if error:
        return HTMLResponse(f"Login no GitHub cancelado ({html.escape(error)}). <a href='/'>Voltar</a>",
                            status_code=400)
    esperado = request.cookies.get(COOKIE_STATE)
    if not code or not esperado or not secrets.compare_digest(state, esperado):
        return HTMLResponse("Pedido OAuth inválido (state não confere). <a href='/'>Voltar</a>", status_code=400)

    # 3. troca o code (curto, de uso único) pelo access_token, servidor-a-servidor
    try:
        token = github_api.exchange_code(code)
    except Exception as e:
        return HTMLResponse(f"Falha a obter o token do GitHub: {html.escape(str(e))}. <a href='/'>Voltar</a>",
                            status_code=502)

    resp = RedirectResponse(_local(request.cookies.get(COOKIE_NEXT, "/")), status_code=302)
    resp.set_cookie(COOKIE_TOKEN, token, httponly=True, samesite="lax")
    resp.delete_cookie(COOKIE_STATE)   # o state só serve uma vez
    resp.delete_cookie(COOKIE_NEXT)
    return resp


# ---- Elemento A: indexar ficheiros do GitHub ----
# 5 ficheiros com os termos
@router.post("/index", response_class=HTMLResponse)
def index_from_github(request: Request, q: str = Form("")):
    voltar = f"/search?q={quote(q)}"
    token = request.cookies.get(COOKIE_TOKEN)
    if not token:
        # sem login: vai ao GitHub e volta a esta pesquisa
        return RedirectResponse(f"/github/login?next={quote(voltar)}", status_code=303)

    urls, enviados, msg = [], [], ""
    try:
        urls = github_api.search_code(token, q, 5)
    except requests.HTTPError as e:
        codigo = e.response.status_code
        if codigo == 401:
            # token revogado/expirado: novo login
            resp = RedirectResponse(f"/github/login?next={quote(voltar)}", status_code=303)
            resp.delete_cookie(COOKIE_TOKEN)
            return resp
        msg = {403: "limite de pedidos do GitHub atingido, tentar daqui a 1 minuto",
               429: "limite de pedidos do GitHub atingido, tentar daqui a 1 minuto",
               422: "o GitHub não aceitou estes termos de pesquisa"}.get(codigo, f"erro {codigo} do GitHub")
    except requests.RequestException:
        msg = "não foi possível contactar o GitHub"

    for url in urls:
        try:
            gateway.submit(url)
            enviados.append(url)
        except grpc.RpcError as e:
            msg = f"Gateway indisponível ({e.code().name})"
            break
    if not msg:
        msg = f"{len(enviados)} ficheiros do GitHub enviados para indexar" if enviados \
            else "o GitHub não encontrou ficheiros com estes termos"

    # mostra a mesma página de resultados, com o aviso do GitHub por cima
    reply, erro = None, ""
    try:
        reply = gateway.search(q, 0)
    except grpc.RpcError as e:
        erro = f"Gateway indisponível ({e.code().name})"
    return templates.TemplateResponse(request, "search.html", {
        "q": q, "page": 0, "reply": reply, "erro": erro, "gh_msg": msg, "gh_urls": enviados})
