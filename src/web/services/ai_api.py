"""Pedido REST a uma API de IA no formato "chat completions".   Responsável: Elemento A

Serve para OpenAI, Gemini (endpoint compatível com OpenAI), Ollama, etc.: muda só o
ai_url, ai_model e ai_api_key no segredos.json.
"""
import requests

from common import config

SYSTEM_PROMPT = (
    "És o assistente do motor de pesquisa Googol. Escreve em português de Portugal, "
    "num só parágrafo curto (até 5 frases), uma análise contextualizada da pesquisa, "
    "baseada nas citações dos resultados. Não inventes factos que não estejam nas citações."
)


# ---- Elemento A: IA REST ----
# pede análise à IA
def analyse(query, snippets):
    s = config.load_secrets()
    citacoes = "\n".join(f"- {c}" for c in snippets if c) or "(sem resultados no índice)"
    body = {
        "model": s["ai_model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Pesquisa: {query}\n\nCitações dos resultados:\n{citacoes}"},
        ],
    }
    r = requests.post(s["ai_url"], json=body,
                      headers={"Authorization": f"Bearer {s['ai_api_key']}"}, timeout=30)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()
