"""Ligação gRPC à Gateway da Meta 1. O servidor Web é só mais um cliente dela."""
import grpc

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config

_cfg = config.load()
stub = pb_grpc.GatewayStub(grpc.insecure_channel(_cfg["gateway"]))


def submit(url):
    # 15 s: a Gateway tenta a Fila 3x (3 s cada) com esperas de 0,5+1+2 s, ~12,5 s no pior caso
    # pede à Gateway para indexar um URL (o mesmo que a opção 1 do Cliente)
    return stub.Submit(pb.SubmitRequest(url=url), timeout=15)


def search(query, page=0):
    # pesquisa: 10 resultados por página
    return stub.Search(pb.GwSearchRequest(query=query, page=page), timeout=10)


def inbound(url, page=0):
    # páginas que apontam para este URL
    return stub.Inbound(pb.InboundRequest(url=url, page=page), timeout=10)
