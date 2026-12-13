"""GitHub: login OAuth 2.0 e indexar 5 ficheiros com os termos da pesquisa.   Responsável: Elemento A

Fluxo OAuth 2.0 (authorization code), feito à mão com requests (o enunciado pede para não
usar bibliotecas que escondam os detalhes):
  1. /github/login     -> redireciona o browser para o GitHub (client_id, redirect_uri, state)
  2. GitHub            -> o utilizador aceita e o GitHub volta a /github/callback?code=...&state=...
  3. /github/callback  -> troca o code por um access_token (POST ao GitHub, com o client_secret)
  4. /github/index     -> GET /search/code com o token; os 5 primeiros URLs vão para a Gateway
"""
import secrets
from urllib.parse import quote, urlencode

import grpc
import requests
from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from web.services import gateway, github_api
from web.views import templates

router = APIRouter(prefix="/github")

# nomes dos cookies (todos httponly: o JavaScript da página não os consegue ler)
COOKIE_STATE = "gh_state"   # state do pedido OAuth em curso (dura 10 min)
COOKIE_NEXT = "gh_next"     # página para onde voltar depois do login
COOKIE_TOKEN = "gh_token"   # access_token do GitHub (cookie de sessão: some ao fechar o browser)


# cookie com as opções seguras
def _set_cookie(resp, request, nome, valor, max_age=None):
    # httponly: o JavaScript não lê; samesite=lax: não segue em pedidos de outros sites;
    # secure: só viaja por HTTPS (ligado quando o site corre em https, desligado em http://localhost)
    resp.set_cookie(nome, valor, max_age=max_age, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https")


# endereço do nosso callback
def _redirect_uri(request):
    # http ou https conforme o site está a correr; tem de estar registado na OAuth App
    return str(request.url_for("callback"))


# página de erro (template erro.html: o HTML fica no template, não no Python; o Jinja escapa a mensagem)
def _erro(request, msg, status, voltar="/"):
    return templates.TemplateResponse(request, "erro.html", {"msg": msg, "voltar": voltar}, status_code=status)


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
    try:
        url = github_api.authorize_url(state, _redirect_uri(request))
    except (FileNotFoundError, KeyError):
        # sem segredos.json (ou sem github_client_id): mensagem simples, nunca uma exceção
        return _erro(request, "Login no GitHub indisponível: falta configurar o segredos.json (ver README).",
                     503, _local(next))
    resp = RedirectResponse(url, status_code=302)
    _set_cookie(resp, request, COOKIE_STATE, state, max_age=600)
    _set_cookie(resp, request, COOKIE_NEXT, _local(next), max_age=600)
    return resp


# o GitHub volta aqui
@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = ""):
    # 2. o GitHub volta aqui com ?code=...&state=... (ou ?error=access_denied se o utilizador recusou)
    if error:
        return _erro(request, f"Login no GitHub cancelado ({error}).", 400)
    esperado = request.cookies.get(COOKIE_STATE)
    if not code or not esperado or not secrets.compare_digest(state, esperado):
        return _erro(request, "Pedido OAuth inválido (state não confere).", 400)

    # 3. troca o code (curto, de uso único) pelo access_token, servidor-a-servidor
    try:
        token = github_api.exchange_code(code, _redirect_uri(request))
    except Exception as e:
        return _erro(request, f"Falha a obter o token do GitHub: {e}.", 502)

    resp = RedirectResponse(_local(request.cookies.get(COOKIE_NEXT, "/")), status_code=302)
    _set_cookie(resp, request, COOKIE_TOKEN, token)   # sem max_age: cookie de sessão
    resp.delete_cookie(COOKIE_STATE)   # o state só serve uma vez
    resp.delete_cookie(COOKIE_NEXT)
    return resp


# ---- Elemento A: indexar ficheiros do GitHub ----
# 5 ficheiros com os termos
@router.post("/index")
def index_from_github(request: Request, q: str = Form("")):
    voltar = f"/search?q={quote(q)}"
    token = request.cookies.get(COOKIE_TOKEN)
    if not token:
        # sem login: vai ao GitHub e volta a esta pesquisa
        return RedirectResponse(f"/github/login?next={quote(voltar)}", status_code=303)

    urls, enviados, estado = [], [], ""
    try:
        urls = github_api.search_code(token, q, 5)
    except requests.HTTPError as e:
        codigo = e.response.status_code
        if codigo == 401:
            # token revogado/expirado: novo login
            resp = RedirectResponse(f"/github/login?next={quote(voltar)}", status_code=303)
            resp.delete_cookie(COOKIE_TOKEN)
            return resp
        estado = {403: "limite", 429: "limite", 422: "termos"}.get(codigo, "erro")
    except requests.RequestException:
        estado = "rede"

    for url in urls:
        try:
            gateway.submit(url)
            enviados.append(url)
        except grpc.RpcError:
            estado = "gateway"
            break
    if not estado:
        estado = "ok" if enviados else "vazio"

    # Post/Redirect/Get: volta à página de resultados normal (/search, do Elemento B) com o
    # resultado na query string. Assim não repetimos o código da página, e um F5 não volta
    # a mandar os 5 URLs nem a gastar outro pedido ao GitHub.
    params = urlencode([("q", q), ("gh", estado)] + [("gh_url", u) for u in enviados])
    return RedirectResponse(f"/search?{params}", status_code=303)
