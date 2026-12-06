"""Estatísticas em tempo real por WebSocket.   Responsável: Elemento B

Como funciona (é um "relato de rádio"):
  - UMA thread (_ouvir_gateway) abre UMA stream WatchStats à Gateway (gRPC) e fica parada
    no "for" até a Gateway mandar uma versão nova das estatísticas.
  - Cada Stats que chega é convertido para JSON e enviado a TODOS os browsers ligados a
    /ws/stats. Quem se liga a meio recebe logo o último estado (_ultimo).
  - Sem refrescamento periódico: o browser só recebe mensagens quando algo muda.

Porquê uma só stream: cada stream WatchStats aberta ocupa uma thread da Gateway enquanto
dura. Com uma stream por browser, 30 browsers prendiam 30 das 32 threads da Gateway.

A ponte thread -> event loop: o "for" da stream gRPC é bloqueante, por isso corre numa thread
normal. Os WebSockets do FastAPI vivem no event loop (asyncio), noutra thread. Uma thread
normal não pode fazer "await", por isso entrega o envio ao event loop com
asyncio.run_coroutine_threadsafe(corrotina, loop).
"""
import asyncio
import json
import threading
import time

import grpc
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from google.protobuf import empty_pb2
from google.protobuf.json_format import MessageToDict

from web.services import gateway

router = APIRouter()

_clientes = set()       # WebSockets abertos. Só é usado no event loop (uma thread), por isso não precisa de lock
_ultimo = None          # último estado em JSON, para quem se liga a meio
_loop = None            # event loop do FastAPI (guardado quando o 1.º browser se liga)
_thread = None          # thread que ouve a Gateway (só existe uma)
_arranque = threading.Lock()


# ---------------------------------------------------------------- lado da thread (gRPC)

def _publicar(texto):
    """Guarda o estado e pede ao event loop que o envie a todos (chamado pela thread)."""
    global _ultimo
    if texto == _ultimo:
        return                      # nada mudou (ex.: 2.ª tentativa falhada seguida): não incomoda os browsers
    _ultimo = texto
    asyncio.run_coroutine_threadsafe(_enviar_a_todos(texto), _loop)   # ponte thread -> event loop


def _ouvir_gateway():
    """Thread: lê a stream WatchStats para sempre. Se a Gateway cair, avisa os browsers,
    espera (1, 2, 4, 5, 5... s) e volta a ligar."""
    espera = 1
    while True:
        try:
            for stats in gateway.stub.WatchStats(empty_pb2.Empty()):    # bloqueia até haver novidade
                espera = 1
                _publicar(json.dumps(MessageToDict(
                    stats,
                    preserving_proto_field_name=True,               # avg_response_tenths (não avgResponseTenths)
                    always_print_fields_with_no_presence=True)))    # inclui os campos a 0 (o proto3 omite-os)
        except grpc.RpcError as e:
            print(f"[stats_ws] Gateway indisponível ({e.code().name}), nova tentativa em {espera} s")
        # a stream acabou (Gateway em baixo ou desligou-se): avisa e volta a tentar
        _publicar(json.dumps({"gateway_em_baixo": True}))
        time.sleep(espera)
        espera = min(espera * 2, 5)


# ---------------------------------------------------------------- lado do event loop (WebSockets)

async def _enviar_a_todos(texto):
    """Broadcast: envia o texto a cada browser ligado; quem já fechou sai do conjunto."""
    for ws in list(_clientes):          # list(): cópia, porque o conjunto pode mudar durante os await
        try:
            await ws.send_text(texto)
        except Exception:
            _clientes.discard(ws)


def _garantir_thread():
    """Arranca a thread na 1.ª ligação (assim já sabemos qual é o event loop)."""
    global _loop, _thread
    with _arranque:
        if _thread is None:
            _loop = asyncio.get_running_loop()
            _thread = threading.Thread(target=_ouvir_gateway, name="watch-stats", daemon=True)
            _thread.start()


@router.websocket("/ws/stats")
async def stats(ws: WebSocket):
    await ws.accept()
    _garantir_thread()
    _clientes.add(ws)
    try:
        if _ultimo:
            await ws.send_text(_ultimo)     # estado atual, sem esperar pela próxima mudança
        while True:
            await ws.receive_text()         # o browser não manda nada: isto só serve para dar pelo fecho
    except WebSocketDisconnect:
        pass
    finally:
        _clientes.discard(ws)
