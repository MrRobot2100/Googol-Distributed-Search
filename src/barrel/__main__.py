"""Index Storage Barrel: réplica do índice (DESIGN §3 e §5).

Responsáveis: Elemento A (Apply, reencaminhamento, Sync, Digest = multicast fiável)
              Elemento B (Search, Inbound, Info, persistência)

Correr (dentro de src/):  python -m barrel --id b1
                          python -m barrel --id b2
"""
import argparse
import threading
from concurrent import futures

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.rpc import todo


class BarrelServicer(pb_grpc.BarrelServicer):
    def __init__(self, barrel_id, cfg):
        self.barrel_id = barrel_id
        self.cfg = cfg
        self.lock = threading.RLock()   # protege todas as estruturas abaixo
        self.pages = {}                 # url -> {"title": ..., "snippet": ...}
        self.index = {}                 # palavra -> set(url)
        self.inbound = {}               # url -> set(url_origem), também para URLs ainda não indexados
        self.applied = set()            # (sender, seq) dos updates já aplicados
        self.state = pb.ACTIVE          # TODO (A): SYNCING durante o Sync do arranque, ACTIVE no fim

    # ---- Elemento A: multicast fiável ----
    def Apply(self, request, context):
        todo(context, "Apply: dedupe por MsgId, log, atualizar índice, ACK, reencaminhar")

    def Sync(self, request, context):
        todo(context, "Sync: devolver (stream) os updates que o chamador não tem")

    def Digest(self, request, context):
        todo(context, "Digest: devolver (stream) os MsgIds já aplicados")

    # ---- Elemento B: pesquisa e estado ----
    def Search(self, request, context):
        todo(context, "Search: interseção dos termos, ordenar por backlinks, 10 por página")

    def Inbound(self, request, context):
        todo(context, "Inbound: páginas que apontam para o URL")

    def Info(self, request, context):
        todo(context, "Info: estado, nº de páginas e de palavras")


def serve():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", required=True, help="id do Barrel no config.json (b1, b2)")
    args = parser.parse_args()

    cfg = config.load()
    port = config.port_of(config.barrel_address(cfg, args.id))
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb_grpc.add_BarrelServicer_to_server(BarrelServicer(args.id, cfg), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"Barrel {args.id} a correr no porto {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
