"""Pedido REST a uma API de IA no formato "chat completions".   Responsável: Elemento A

Serve para OpenAI, Gemini (endpoint compatível com OpenAI), Ollama, etc.: muda só o
ai_url, ai_model e ai_api_key no segredos.json.
"""
import requests

from common import config


# ---- Elemento A: IA REST ----
def analyse(query, snippets):
    # pede análise à IA
    # TODO: montar as messages (system + user com a pesquisa e as citações),
    #       requests.post(s["ai_url"], json={"model": s["ai_model"], "messages": [...]},
    #                     headers={"Authorization": f"Bearer {s['ai_api_key']}"}, timeout=30)
    #       -> devolver resposta["choices"][0]["message"]["content"]
    raise NotImplementedError
