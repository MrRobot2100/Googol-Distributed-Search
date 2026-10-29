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
from common.outbox import Outbox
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
        self.state = pb.SYNCING         # passa a ACTIVE no fim do _startup_sync
        DATA_DIR.mkdir(exist_ok=True)
        self.log_path = DATA_DIR / f"{barrel_id}.log"   # ex.: data/b1.log
        with self.lock:
            self._replay_log()
        # uma pasta "por entregar" para cada colega (os outros Barrels do config.json)
        self.peers = {
            b["id"]: Outbox(b["id"], pb_grpc.BarrelStub(grpc.insecure_channel(b["address"])))
            for b in cfg["barrels"] if b["id"] != barrel_id
        }

        
    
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

    
    # ---- Elemento A: multicast fiável (Apply, reencaminhamento, Sync, Digest) ----
    def Apply(self, request, context):
        # recebe uma ficha
        msg_id = (request.id.sender, request.id.seq)
        with self.lock:
            if msg_id in self.applied:  # já arquivada: não conta outra vez
                return pb.ApplyAck(id=request.id, duplicate=True)
            self._append_log(request)  # 1.º no disco: se morrer agora, não se perde
            self._apply_to_memory(request)  # 2.º no fichário (também junta ao applied)
        print(f"Apply: {request.url} ({request.id.sender} #{request.id.seq})")
        if not request.forwarded:  # 1.ª vez que a vejo e veio do Downloader: passa uma cópia aos colegas
            self._forward(request)
        return pb.ApplyAck(id=request.id, duplicate=False)

    def _forward(self, update):
        # envia cópia aos colegas
        copy = pb.IndexUpdate()
        copy.CopyFrom(update)
        copy.forwarded = True  # quem a recebe não a volta a reencaminhar
        for outbox in self.peers.values():
            outbox.add(copy)

    def Sync(self, request, context):
        # dá as fichas que faltam
        known = {(m.sender, m.seq) for m in request.known}
        for update in self._read_log():
            if (update.id.sender, update.id.seq) not in known:
                yield update

    def Digest(self, request, context):
        # lista as fichas que tenho(muito mais leve)
        with self.lock:
            ids = list(self.applied)  # cópia, para não segurar o lock durante o envio
        for sender, seq in ids:
            yield pb.MsgId(sender=sender, seq=seq)

    def _read_log(self):
        # todas as fichas do log
        with self.lock:  # ninguém escreve no log enquanto o leio
            data = self.log_path.read_bytes() if self.log_path.exists() else b""  #ir buscar, pq o barrel guarda indices
        for line in data.split(b"\n"):
            line = line.strip()
            if line:
                yield pb.IndexUpdate.FromString(base64.b64decode(line))  #entrega uma de cada vez

    def _startup_sync(self):
        # põe-se igual aos colegas
        for peer_id, outbox in self.peers.items():
            try:
                # pull: peço  o que me falta
                with self.lock:
                    known = [pb.MsgId(sender=s, seq=q) for s, q in self.applied]
                pulled = 0
                for update in outbox.stub.Sync(pb.SyncRequest(requester_id=self.barrel_id, known=known), timeout=30):
                    update.forwarded = True  #não reencaminhar
                    self.Apply(update, None)
                    pulled += 1
                # push: mando o que só eu tenho (pelo outbox, com retry)
                peer_has = {(m.sender, m.seq) for m in outbox.stub.Digest(empty_pb2.Empty(), timeout=30)}
                pushed = 0
                for update in self._read_log():
                    if (update.id.sender, update.id.seq) not in peer_has:
                        update.forwarded = True
                        outbox.add(update)
                        pushed += 1
                print(f"Sync com {peer_id}: recebi {pulled}, enviei {pushed}")
            except grpc.RpcError as e:
                print(f"Sync com {peer_id}: indisponível ({e.code().name}), fico com o que tenho")
        self.state = pb.ACTIVE  # a Gateway já me pode mandar pesquisas
        print(f"Barrel {self.barrel_id}: ACTIVE")

    # ---- Elemento B: pesquisa e estado ----
    def Search(self, request, context):
        """Páginas com TODAS as palavras, ordenadas por nº de ligações recebidas, 10 de cada vez. 
        As palavras já vêm normalizadas pela Gateway. Só lê, por isso pode ser repetida noutro Barrel."""
        terms = set(request.terms)
        page_size = request.page_size or 10
        with self.lock:
            if not terms:
                return pb.SearchReply(served_by=self.barrel_id)
            sets = [self.index.get(t, set()) for t in terms]
            hits = set.intersection(*sets)
            ranked = sorted(hits, key=lambda url: (-len(self.inbound.get(url, ())), url))
            total = len(ranked)
            start = request.page * page_size
            chosen = ranked[start:start + page_size]
            results = [
                pb.Result(url=u, title=self.pages[u]["title"], snippet=self.pages[u]["snippet"],
                          inbound_count=len(self.inbound.get(u, ())))
                for u in chosen
            ]
        return pb.SearchReply(results=results, total=total, served_by=self.barrel_id)

    def Inbound(self, request, context):
        """Páginas conhecidas que apontam para este URL, 10 de cada vez."""
        page_size = request.page_size or 10
        with self.lock:
            sources = sorted(self.inbound.get(request.url, ()))
        start = request.page * page_size
        return pb.InboundReply(urls=sources[start:start + page_size], total=len(sources),
                               served_by=self.barrel_id)

    def Info(self, request, context):
        """A Gateway pergunta isto de 2 em 2 s: estás vivo? em que estado? que tamanho tens?"""
        with self.lock:
            return pb.BarrelInfo(barrel_id=self.barrel_id, state=self.state,
                                 pages=len(self.pages), words=len(self.index),
                                 applied=len(self.applied))

def serve():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", required=True, help="id do Barrel no config.json (b1, b2)")
    args = parser.parse_args()

    cfg = config.load()
    port = config.port_of(config.barrel_address(cfg, args.id))
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    servicer = BarrelServicer(args.id, cfg)
    pb_grpc.add_BarrelServicer_to_server(servicer, server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"Barrel {args.id} a correr no porto {port} (SYNCING)")
    servicer._startup_sync()  # depois do start: o colega também pode estar a sincronizar comigo
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
