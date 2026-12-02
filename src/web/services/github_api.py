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
def authorize_url(state):
    # URL da página de login
    s = config.load_secrets()
    params = {
        "client_id": s["github_client_id"],
        "redirect_uri": s["github_redirect_uri"],
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(code):
    # troca code por token
    # TODO: requests.post(TOKEN_URL, data={client_id, client_secret, code, redirect_uri},
    #                     headers={"Accept": "application/json"}) -> devolver access_token
    raise NotImplementedError


def search_code(token, query, n=5):
    # URLs de n ficheiros
    # TODO: requests.get(SEARCH_CODE_URL, params={"q": query, "per_page": n},
    #                    headers={"Authorization": f"Bearer {token}",
    #                             "Accept": "application/vnd.github+json"})
    #       -> lista com o "html_url" de cada item
    raise NotImplementedError
