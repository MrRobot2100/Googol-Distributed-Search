"""URL Queue: fila de URLs a visitar (DESIGN §7).   Responsável: Elemento A

Correr (dentro de src/):  python -m queue_server
"""
import json
import os
import threading
import time
import uuid
from collections import deque
from concurrent import futures
from pathlib import Path

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config

LEASE_SECONDS = 60  # tempo que um Downloader tem para acabar um URL
MAX_ATTEMPTS = 3    # max tentativas de cada url
SWEEP_SECONDS = 5   # varredor passa a cada 5 sec
SAVE_SECONDS = 5    # grava a fila em disco a cada 5 sec
STATE_FILE = Path(__file__).resolve().parents[2] / "data" / "queue.json"


# ---- Elemento A: URL Queue ----
class UrlQueueServicer(pb_grpc.UrlQueueServicer):
    # quadro de tarefas
    def __init__(self):
        # estado da fila
        self.pending = deque()        # URLs esperam pelo downloader
        self.seen = set()             # todos os URLs que já entraram
        self.leases = {}              # lease_id -> (url, deadline) emprestados
        self.attempts = {}            # url -> nº de falhas
        self.lock = threading.Lock()
        self._load()  # se a Queue já correu antes, retoma onde ficou

    def Put(self, request, context):
        # junta URLs novos
        added = 0
        with self.lock:  # garante que apenas uma thread entra de cada vez
            # com priority percorre ao contrário: os appendleft mantêm a ordem pedida
            urls = reversed(request.urls) if request.priority else request.urls
            for url in urls:
                if url not in self.seen:  # garante que nunca foi visto antes
                    self.seen.add(url)
                    if request.priority:   # pedido do utilizador: vai para a frente
                        self.pending.appendleft(url)
                    else:                  # link descoberto: vai para o fim
                        self.pending.append(url)
                    added += 1
                elif request.priority and url in self.pending:
                    # já estava à espera lá atrás: passa para a frente
                    self.pending.remove(url)
                    self.pending.appendleft(url)
            waiting = len(self.pending)
        print(f"Put: +{added} novos, {waiting} na fila")
        return pb.PutReply(added=added)

    def Take(self, request, context):
        # entrega um URL
        with self.lock:
            if not self.pending:
                return pb.TakeReply()  # fila vazia: url ""
            url = self.pending.popleft()  # tira primeiro url da fila
            lease_id = uuid.uuid4().hex   # gerar senha única
            deadline = time.monotonic() + LEASE_SECONDS
            self.leases[lease_id] = (url, deadline)
        print(f"Take: {url} -> {request.downloader_id}")
        return pb.TakeReply(url=url, lease_id=lease_id)

    def Done(self, request, context):
        # tarefa feita
        with self.lock:
            lease = self.leases.pop(request.lease_id, None)  # procura a senha e risca-a
            if lease is not None:
                self.attempts.pop(lease[0], None)  # apaga as tentativas pq já não interessa
        return empty_pb2.Empty()

    def Fail(self, request, context):
        # tarefa falhou
        with self.lock:
            lease = self.leases.pop(request.lease_id, None)
            if lease is None:  # se já foi tratado
                return empty_pb2.Empty()
            url = lease[0]
            fails = self.attempts.get(url, 0) + 1  # soma uma tentativa
            if fails < MAX_ATTEMPTS:  # vê se já está no max
                self.attempts[url] = fails  # atualiza as attempts
                self.pending.append(url)    # volta a meter na fila
                print(f"Fail: {url} volta à fila ({fails} falha(s))")
            else:  # 3 falhas: desiste, não volta à fila
                self.attempts.pop(url, None)
                print(f"Fail: {url} desisto ao fim de {fails} falhas")
        return empty_pb2.Empty()

    def sweep_expired(self):
        # recupera leases expirados
        while True:  # a cada 5 segundos passa o varredor
            time.sleep(SWEEP_SECONDS)
            now = time.monotonic()
            with self.lock:
                # lista que verifica quais senhas já passaram da deadline
                expired = [lid for lid, (url, deadline) in self.leases.items()
                           if deadline < now]
            for lid in expired:
                print(f"Lease expirado: {lid}")
                self.Fail(pb.LeaseRef(lease_id=lid), None)  # chama o fail, volta à fila

    def _save(self):
        # grava a fila em disco
        with self.lock:
            state = {
                # os URLs emprestados também: se a Queue morrer, voltam à fila
                "pending": list(self.pending) + [url for url, _ in self.leases.values()],
                "seen": list(self.seen),
                "attempts": dict(self.attempts),
            }
        STATE_FILE.parent.mkdir(exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, STATE_FILE)  # troca de uma vez: nunca fica um ficheiro a meio

    def _load(self):
        # relê a fila do disco
        if not STATE_FILE.exists():
            return  # primeira vez que a Queue arranca
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        self.pending = deque(state["pending"])
        self.seen = set(state["seen"])
        self.attempts = state["attempts"]
        print(f"Queue retomada: {len(self.pending)} na fila, {len(self.seen)} vistos")

    def autosave(self):
        # grava de 5 em 5 s
        while True:
            time.sleep(SAVE_SECONDS)
            self._save()


def serve():
    # arranca a Queue
    cfg = config.load()
    port = config.port_of(cfg["queue"])
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    servicer = UrlQueueServicer()
    pb_grpc.add_UrlQueueServicer_to_server(servicer, server)
    # o varredor vai numa thread à parte, morre sozinha quando fecho
    threading.Thread(target=servicer.sweep_expired, daemon=True).start()
    threading.Thread(target=servicer.autosave, daemon=True).start()
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"URL Queue a correr no porto {port}")
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:  # Ctrl+C: grava antes de sair
        servicer._save()
        print("Queue gravada em data/queue.json")


if __name__ == "__main__":
    serve()
