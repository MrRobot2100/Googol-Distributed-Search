"""Análise contextualizada com IA na página de resultados.   Responsável: Elemento A

A página de resultados pede /ai/analise?q=... por AJAX (fetch), para os resultados aparecerem
logo e o texto da IA chegar quando estiver pronto.
"""
import grpc
import requests
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from web.services import ai_api, gateway

router = APIRouter(prefix="/ai")


# ---- Elemento A: análise com IA ----
# texto da IA para a pesquisa
@router.get("/analise")
def analise(q: str = "", page: int = 0):
    if not q.strip():
        return JSONResponse({"texto": ""})
    try:
        reply = gateway.search(q, page)
        citacoes = [r.snippet for r in reply.results]
    except grpc.RpcError:
        citacoes = []   # sem Gateway, a IA analisa só os termos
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
