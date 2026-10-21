"""URL Queue: fila de URLs a visitar (DESIGN §7).   Responsável: Elemento A

Correr (dentro de src/):  python -m queue_server
"""
from concurrent import futures

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.rpc import todo


class UrlQueueServicer(pb_grpc.UrlQueueServicer):
    def __init__(self):
        # TODO: pending (deque), seen (set), leases (dict) e um Lock
        pass

    def Put(self, request, context):
        todo(context, "Put: juntar URLs novos (dedupe com seen)")

    def Take(self, request, context):
        todo(context, "Take: tirar 1 URL e criar lease de 60 s")

    def Done(self, request, context):
        todo(context, "Done: apagar o lease")

    def Fail(self, request, context):
        todo(context, "Fail: devolver o URL à fila (máx. 3 tentativas)")


def serve():
    cfg = config.load()
    port = config.port_of(cfg["queue"])
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    pb_grpc.add_UrlQueueServicer_to_server(UrlQueueServicer(), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"URL Queue a correr no porto {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
