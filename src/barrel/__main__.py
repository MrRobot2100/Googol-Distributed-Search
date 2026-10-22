"""Index Storage Barrel: réplica do índice (DESIGN §3 e §5).

Responsáveis: Elemento A (Apply, reencaminhamento, Sync, Digest = multicast fiável)
              Elemento B (Search, Inbound, Info, persistência)

Correr (dentro de src/):  python -m barrel --id b1
                          python -m barrel --id b2
"""
import argparse
import threading
from concurrent import futures
from turtle import update

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.rpc import todo

import base64
import os
from pathlib import Path

# pasta data/ na raiz do repo (está no .gitignore, por isso os logs não vão para o git)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"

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
        DATA_DIR.mkdir(exist_ok=True)
        self.log_path = DATA_DIR / f"{barrel_id}.log"   # ex.: data/b1.log
        with self.lock:
            self._replay_log()

        
    
    # ---- Elemento B: persistência ----
    def _append_log(self, update):
        """2)Escreve o update no fim do log. O Apply (A) chama isto dentro do lock,
        ANTES de atualizar as estruturas em memória."""
        line = base64.b64encode(update.SerializeToString()).decode("ascii")
        with open(self.log_path, "a", encoding="ascii") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _apply_to_memory(self, update):
        """3)Põe um update nas estruturas. Usado no arranque (_replay_log) e pelo Apply (A),
         que o chama DEPOIS do _append_log. Quem chama tem de ter o lock."""
        url = update.url
        self.pages[url] = {"title": update.title, "snippet": update.snippet}
        for word in update.words:
            self.index.setdefault(word, set()).add(url)
        for link in update.links:
            if link != url:   # uma página a apontar para si própria não conta
                self.inbound.setdefault(link, set()).add(url)
        self.applied.add((update.id.sender, update.id.seq))
    
    def _replay_log(self):
        """4)0No arranque: relê o log do princípio ao fim e volta a encher as estruturas."""
        if not self.log_path.exists():
            return                                   # primeira vez que este Barrel arranca
        data = self.log_path.read_bytes()
        lines = data.split(b"\n")
        complete, last = lines[:-1], lines[-1]       # tudo antes do último \n está completo
        for line in complete:
            line = line.strip()                      # tira o \r que o Windows põe no fim
            if line:
                update = pb.IndexUpdate.FromString(base64.b64decode(line))
                self._apply_to_memory(update)
        if last.strip():
            # sobrou um bocado sem \n: crash a meio de uma escrita. Corta-o do ficheiro.
            with open(self.log_path, "r+b") as f:
                f.truncate(len(data) - len(last))
            print("Aviso: a última linha do log estava incompleta e foi descartada")
        print(f"Barrel {self.barrel_id}: log relido, {len(self.pages)} páginas, {len(self.applied)} updates")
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
