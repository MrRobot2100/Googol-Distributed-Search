"""Estatísticas em tempo real por WebSocket.   Responsável: Elemento B

Ideia: uma thread lê o stream WatchStats da Gateway (gRPC) e, a cada Stats que chega,
envia-o em JSON a todos os browsers ligados a /ws/stats. Sem refrescamento periódico.
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/stats")
async def stats(ws: WebSocket):
    await ws.accept()
    # TODO (Elemento B): enviar as estatísticas sempre que a Gateway mandar uma nova versão
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
