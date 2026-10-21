"""Downloader: visita páginas e envia-as aos Barrels (DESIGN §4 e §5).   Responsável: Elemento A

Correr (dentro de src/):  python -m downloader      (vários ao mesmo tempo, em terminais diferentes)
"""
import uuid

import grpc

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config

# Sem User-Agent a Wikipédia responde 403 (visto no PL3)
HEADERS = {"User-Agent": "GoogolBot/0.1 (projeto SD FCTUC)"}
FETCH_TIMEOUT = 10


def run():
    cfg = config.load()
    my_id = f"dl-{uuid.uuid4().hex[:8]}"  # novo em cada arranque ("incarnation", t05)
    queue = pb_grpc.UrlQueueStub(grpc.insecure_channel(cfg["queue"]))
    barrels = {
        b["id"]: pb_grpc.BarrelStub(grpc.insecure_channel(b["address"]))
        for b in cfg["barrels"]
    }
    print(f"Downloader {my_id} a arrancar")

    # TODO (DESIGN §4):
    #   loop:
    #     url, lease = queue.Take(...)       vazio -> sleep(1)
    #     descarregar com requests (HEADERS, FETCH_TIMEOUT); erro -> queue.Fail(lease)
    #     BeautifulSoup -> título, citação, palavras (common.text), links absolutos
    #     IndexUpdate com MsgId(my_id, seq) -> multicast fiável aos Barrels (DESIGN §5)
    #     queue.Put(links); queue.Done(lease)


if __name__ == "__main__":
    run()
