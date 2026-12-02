"""Análise contextualizada com IA na página de resultados.   Responsável: Elemento A

A página de resultados pede /ai/analise?q=... por AJAX (fetch), para os resultados aparecerem
logo e o texto da IA chegar quando estiver pronto.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from web.services import ai_api

router = APIRouter(prefix="/ai")


# ---- Elemento A: análise com IA ----
@router.get("/analise")
def analise(q: str = "", page: int = 0):
    # texto da IA para a pesquisa
    # TODO passo 4: ir buscar as citações dos resultados (gateway.search) e
    #               chamar ai_api.analyse(q, citacoes)
    return JSONResponse({"texto": "TODO: análise com IA"})
