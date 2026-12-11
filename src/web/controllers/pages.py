"""Páginas principais: indexar, pesquisar, ligações recebidas.   Responsável: Elemento B

Toda a lógica fica aqui (no controller); os templates só mostram o que recebem.
Nunca se mostra uma exceção ao utilizador: os erros da Gateway viram mensagens simples.
"""
import grpc
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from web.services import gateway
from web.views import templates

router = APIRouter()

POR_PAGINA = 10   # a Gateway devolve sempre 10 resultados por página

# erro gRPC -> mensagem para o utilizador (o código técnico só aparece na consola)
_ERROS = {
    grpc.StatusCode.UNAVAILABLE: "O Googol está indisponível neste momento (Gateway, Barrels ou Fila em baixo). Tenta daqui a pouco.",
    grpc.StatusCode.DEADLINE_EXCEEDED: "O Googol demorou demasiado a responder. Tenta outra vez.",
}

# textos do resultado do "Indexar 5 ficheiros do GitHub" (Elemento A), que volta como ?gh=...
_GITHUB = {
    "vazio": "o GitHub não encontrou ficheiros com estes termos",
    "limite": "limite de pedidos do GitHub atingido, tentar daqui a 1 minuto",
    "termos": "o GitHub não aceitou estes termos de pesquisa",
    "rede": "não foi possível contactar o GitHub",
    "gateway": "Gateway indisponível, nem todos os ficheiros foram enviados",
}


def _erro(e, onde):
    # regista o erro técnico na consola e devolve uma frase para a página
    print(f"[web] {onde} falhou: {e.code().name} {e.details()}")
    return _ERROS.get(e.code(), "Ocorreu um erro inesperado. Tenta outra vez.")


def _num_pagina(texto):
    # o ?page= vem do browser e pode ser qualquer coisa ("abc", "-1"): na dúvida, página 0
    try:
        return max(int(texto), 0)
    except (TypeError, ValueError):
        return 0


def _navegacao(page, total):
    # calcula as ligações Anterior/Seguinte (None = não há)
    ultima = max((total - 1) // POR_PAGINA, 0)
    return {
        "anterior": page - 1 if page > 0 else None,
        "seguinte": page + 1 if page < ultima else None,
        "pagina_humana": page + 1,
        "total_paginas": ultima + 1,
    }


def _github(request):
    # resultado do /github/index (Elemento A), lido do ?gh=...&gh_url=...
    estado = request.query_params.get("gh")
    if not estado:
        return None
    # só links do GitHub: a query string vem do browser, não se mostra um "javascript:..."
    urls = [u for u in request.query_params.getlist("gh_url") if u.startswith("https://github.com/")]
    if estado == "ok":
        texto = f"{len(urls)} ficheiros do GitHub enviados para indexar"
    else:
        texto = _GITHUB.get(estado, "erro do GitHub")
    return {"texto": texto, "urls": urls}


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request, "index.html", {})


@router.post("/index", response_class=HTMLResponse)
def index_url(request: Request, url: str = Form("")):
    # o Submit é idempotente (um URL repetido dá "já era conhecido"), por isso um refresh não estraga nada
    url = url.strip()
    ctx = {"url": url, "msg": "", "erro": ""}
    if not url:
        ctx["erro"] = "Escreve o URL que queres indexar."
    else:
        try:
            reply = gateway.submit(url)
            if reply.accepted:
                ctx["msg"], ctx["url"] = reply.message, ""   # correu bem: limpa a caixa
            else:
                ctx["erro"] = reply.message                  # ex.: "URL inválido (...)"
        except grpc.RpcError as e:
            ctx["erro"] = _erro(e, "Submit")
    return templates.TemplateResponse(request, "index.html", ctx)


@router.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", page: str = "0"):
    q, page = q.strip(), _num_pagina(page)
    ctx = {"q": q, "page": page, "reply": None, "erro": "", "github": _github(request), "citacoes": []}
    if not q:
        ctx["erro"] = "Escreve pelo menos uma palavra para pesquisar."
        return templates.TemplateResponse(request, "search.html", ctx)
    try:
        reply = gateway.search(q, page)
    except grpc.RpcError as e:
        ctx["erro"] = _erro(e, "Search")
    else:
        ctx["reply"] = reply
        ctx["citacoes"] = [r.snippet for r in reply.results]   # para a IA (Elemento A)
        ctx.update(_navegacao(page, reply.total))
    return templates.TemplateResponse(request, "search.html", ctx)


@router.get("/inbound", response_class=HTMLResponse)
def inbound(request: Request, url: str = "", page: str = "0"):
    url, page = url.strip(), _num_pagina(page)
    ctx = {"url": url, "page": page, "reply": None, "erro": ""}
    if not url:
        ctx["erro"] = "Falta o URL da página."
        return templates.TemplateResponse(request, "inbound.html", ctx)
    try:
        reply = gateway.inbound(url, page)
    except grpc.RpcError as e:
        ctx["erro"] = _erro(e, "Inbound")
    else:
        ctx["reply"] = reply
        ctx.update(_navegacao(page, reply.total))
    return templates.TemplateResponse(request, "inbound.html", ctx)
