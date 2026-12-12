"""Pedidos REST ao GitHub (OAuth 2.0 + /search/code).   Responsável: Elemento A

Docs: https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps
      https://docs.github.com/en/rest/search/search#search-code
"""
from urllib.parse import urlencode

import requests

from common import config

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
SEARCH_CODE_URL = "https://api.github.com/search/code"


# ---- Elemento A: GitHub REST ----
def authorize_url(state, redirect_uri):
    # URL da página de login
    s = config.load_secrets()
    params = {
        "client_id": s["github_client_id"],
        "redirect_uri": redirect_uri,   # tem de ser um dos Redirect URIs da OAuth App
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(code, redirect_uri):
    # troca code por token: pedido servidor-a-servidor, por isso o client_secret nunca passa pelo browser
    s = config.load_secrets()
    r = requests.post(
        TOKEN_URL,
        data={
            "client_id": s["github_client_id"],
            "client_secret": s["github_client_secret"],
            "code": code,
            "redirect_uri": redirect_uri,   # o mesmo do authorize (o GitHub confirma)
        },
        headers={"Accept": "application/json"},  # sem isto o GitHub responde em form-urlencoded
        timeout=10,
    )
    r.raise_for_status()
    body = r.json()
    if "access_token" not in body:
        # ex.: bad_verification_code (code usado/expirado) ou incorrect_client_credentials
        raise RuntimeError(body.get("error_description") or body.get("error", "sem access_token"))
    return body["access_token"]


def search_code(token, query, n=5):
    # URLs de n ficheiros
    r = requests.get(
        SEARCH_CODE_URL,
        params={"q": query, "per_page": n},
        headers={
            "Authorization": f"Bearer {token}",          # token do utilizador (OAuth)
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=15,
    )
    r.raise_for_status()   # 401: token inválido/revogado; 403/429: limite de pedidos; 422: query inválida
    return [item["html_url"] for item in r.json().get("items", [])[:n]]
