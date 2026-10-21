"""Gateway: único ponto de entrada dos clientes (DESIGN §6).   Responsável: Elemento B

Correr (dentro de src/):  python -m gateway
"""
from concurrent import futures

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.rpc import todo


class GatewayServicer(pb_grpc.GatewayServicer):
    def __init__(self, cfg):
        self.cfg = cfg
        self.queue = pb_grpc.UrlQueueStub(grpc.insecure_channel(cfg["queue"]))
        self.barrels = {
            b["id"]: pb_grpc.BarrelStub(grpc.insecure_channel(b["address"]))
            for b in cfg["barrels"]
        }
        # TODO: estado dos Barrels, contador de pesquisas, tempos, Condition para as stats

    def Submit(self, request, context):
        todo(context, "Submit: passar o URL à Queue (com retry)")

    def Search(self, request, context):
        todo(context, "Search: normalizar, escolher Barrel ACTIVE (round-robin), failover")

    def Inbound(self, request, context):
        todo(context, "Inbound: como o Search, mas para backlinks")

    def WatchStats(self, request, context):
        todo(context, "WatchStats: stream que só emite quando as stats mudam")


def serve():
    cfg = config.load()
    port = config.port_of(cfg["gateway"])
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb_grpc.add_GatewayServicer_to_server(GatewayServicer(cfg), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"Gateway a correr no porto {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
