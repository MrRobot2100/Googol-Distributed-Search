"""Páginas principais: indexar, pesquisar, ligações recebidas.   Responsável: Elemento B

Esqueleto mínimo, já funcional, para o Elemento A ter uma página de resultados onde
encaixar o GitHub e a IA. O Elemento B completa (mensagens de erro, aspeto, etc.).
"""
import grpc
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from web.services import gateway
from web.views import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, msg: str = ""):
    return templates.TemplateResponse(request, "index.html", {"msg": msg})


@router.post("/index", response_class=HTMLResponse)
def index_url(request: Request, url: str = Form(...)):
    try:
        msg = gateway.submit(url).message
    except grpc.RpcError as e:
        msg = f"Gateway indisponível ({e.code().name})"
    return templates.TemplateResponse(request, "index.html", {"msg": msg})


@router.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", page: int = 0):
    reply, erro = None, ""
    try:
        reply = gateway.search(q, page)
    except grpc.RpcError as e:
        erro = f"Gateway indisponível ({e.code().name})"
    return templates.TemplateResponse(request, "search.html",
                                      {"q": q, "page": page, "reply": reply, "erro": erro})


@router.get("/inbound", response_class=HTMLResponse)
def inbound(request: Request, url: str, page: int = 0):
    reply, erro = None, ""
    try:
        reply = gateway.inbound(url, page)
    except grpc.RpcError as e:
        erro = f"Gateway indisponível ({e.code().name})"
    return templates.TemplateResponse(request, "inbound.html",
                                      {"url": url, "page": page, "reply": reply, "erro": erro})
