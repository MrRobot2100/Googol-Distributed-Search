"""Client: interface de consola do Googol (DESIGN §8).   Responsável: Elemento B

Fala só com a Gateway.
Correr (dentro de src/):  python -m client
"""
import grpc

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config

MENU = """
1) Indexar URL
2) Pesquisar
3) Ver páginas que apontam para um URL
4) Estatísticas ao vivo
0) Sair
"""


def run():
    cfg = config.load()
    gateway = pb_grpc.GatewayStub(grpc.insecure_channel(cfg["gateway"]))

    while True:
        option = input(MENU + "> ").strip()
        if option == "0":
            break
        # TODO: chamar gateway.Submit / Search (n/p para paginar) / Inbound / WatchStats
        #       apanhar grpc.RpcError e fazer retry (a Gateway pode estar em baixo)
        print("TODO")


if __name__ == "__main__":
    run()
