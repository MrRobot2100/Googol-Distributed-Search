"""Análise contextualizada com IA na página de resultados.   Responsável: Elemento A

A página de resultados já tem as citações (snippets) dos 10 resultados. O ai.js envia-as por
AJAX (POST JSON) para /ai/analise, depois de a página aparecer. Este controller NÃO volta a
pesquisar na Gateway: uma segunda pesquisa contava a dobrar no top 10 e nos tempos médios
por Barrel (as estatísticas em tempo real).
"""
import requests
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from web.services import ai_api

router = APIRouter(prefix="/ai")

MAX_CITACOES = 10      # uma página de resultados
MAX_CHARS = 300        # por citação (os snippets têm ~200)
MAX_QUERY = 200        # tamanho da pesquisa


# corpo do pedido (JSON)
class PedidoAnalise(BaseModel):
    q: str = ""
    citacoes: list[str] = []


# ---- Elemento A: análise com IA ----
# texto da IA para a pesquisa
@router.post("/analise")
def analise(pedido: PedidoAnalise):
    q = pedido.q.strip()[:MAX_QUERY]
    if not q:
        return JSONResponse({"texto": ""})
    # limites: o browser pode mandar o que quiser, e cada carácter custa tokens à IA
    citacoes = [c.strip()[:MAX_CHARS] for c in pedido.citacoes[:MAX_CITACOES] if c.strip()]
    try:
        texto = ai_api.analyse(q, citacoes)
    except FileNotFoundError:
        texto = "Análise com IA indisponível: falta o segredos.json."
    except KeyError:
        texto = "Análise com IA indisponível: segredos.json incompleto."
    except requests.RequestException as e:
        codigo = getattr(e.response, "status_code", None)
        texto = f"Análise com IA indisponível (erro {codigo or 'de rede'})."
    except (ValueError, IndexError):
        texto = "Análise com IA indisponível: resposta inesperada."
    return JSONResponse({"texto": texto})
