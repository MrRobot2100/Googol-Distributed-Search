"""GitHub: login OAuth 2.0 e indexar 5 ficheiros com os termos da pesquisa.   Responsável: Elemento A

Fluxo OAuth 2.0 (authorization code), feito à mão com requests (o enunciado pede para não
usar bibliotecas que escondam os detalhes):
  1. /github/login     -> redireciona o browser para o GitHub (client_id, redirect_uri, state)
  2. GitHub            -> o utilizador aceita e o GitHub volta a /github/callback?code=...&state=...
  3. /github/callback  -> troca o code por um access_token (POST ao GitHub, com o client_secret)
  4. /github/index     -> GET /search/code com o token; os 5 primeiros URLs vão para a Gateway
"""
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from web.services import github_api

router = APIRouter(prefix="/github")


# ---- Elemento A: OAuth 2.0 ----
@router.get("/login")
def login(request: Request, next: str = "/"):
    # manda o browser ao GitHub
    # TODO passo 1: gerar um state aleatório, guardá-lo, e redirecionar para
    #               github_api.authorize_url(state)
    return HTMLResponse("TODO: login com o GitHub")


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = ""):
    # o GitHub volta aqui
    # TODO passo 2: confirmar o state; github_api.exchange_code(code) -> token;
    #               guardar o token (cookie de sessão) e voltar à página de onde veio
    return HTMLResponse("TODO: callback do GitHub")


# ---- Elemento A: indexar ficheiros do GitHub ----
@router.post("/index")
def index_from_github(request: Request, q: str = ""):
    # 5 ficheiros com os termos
    # TODO passo 3: sem token -> RedirectResponse("/github/login?next=...")
    #               com token -> github_api.search_code(token, q, 5) -> gateway.submit(url) de cada
    return RedirectResponse(f"/search?q={q}", status_code=303)
