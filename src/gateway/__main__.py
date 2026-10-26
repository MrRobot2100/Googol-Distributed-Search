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
from urllib.parse import urldefrag
import time
import threading
from common.text import normalize_words


class GatewayServicer(pb_grpc.GatewayServicer):
    def __init__(self, cfg):
        self.cfg = cfg
        self.queue = pb_grpc.UrlQueueStub(grpc.insecure_channel(cfg["queue"]))
        
        self.barrels = [
            {"id": b["id"], "address": b["address"],
             "stub": pb_grpc.BarrelStub(grpc.insecure_channel(b["address"])),
             "up": True, "state": pb.ACTIVE, "pages": 0, "words": 0}
            for b in cfg["barrels"]
        ]
        self.next = 0                    # de quem é a vez no round-robin
        self.lock = threading.Lock()     # protege self.barrels e self.next
        # arranca a ronda de verificação numa thread à parte (daemon: morre quando a Gateway fecha)
        threading.Thread(target=self._health_loop, daemon=True).start()

    def _candidates(self):
        """Ordem para os Barrels: primeiro os vivos e ACTIVE, em round-robin;
        depois os que parecem mortos (podem ter voltado). 
        Os que estão a sincronizar ficam de fora."""
        with self.lock:
            n = len(self.barrels)
            start = self.next
            self.next = (self.next + 1) % n
            rotated = [self.barrels[(start + i) % n] for i in range(n)]
        ready = [b for b in rotated if b["up"] and b["state"] == pb.ACTIVE]
        others = [b for b in rotated if not b["up"]]
        return ready + others

    def _call_barrel(self, method, request):
        """Chama `method` ("Search" ou "Inbound") no primeiro Barrel que responder (failover).
        Devolve (resposta, id do Barrel, segundos que demorou), ou None se nenhum responder."""
        for b in self._candidates():
            start = time.perf_counter()
            try:
                reply = getattr(b["stub"], method)(request, timeout=3)
                return reply, b["id"], time.perf_counter() - start
            except grpc.RpcError as e:
                print(f"[gateway] {method} falhou no Barrel {b['id']} ({e.code().name}); a tentar o seguinte")
                with self.lock:
                    b["up"] = False
        return None

    def _health_loop(self):
        """Corre numa thread à parte: de 2 em 2 s pergunta Info() a cada Barrel e atualiza as fichas."""
        while True:
            for b in self.barrels:
                try:
                    info = b["stub"].Info(empty_pb2.Empty(), timeout=1)
                    new = {"up": True, "state": info.state, "pages": info.pages, "words": info.words}
                except grpc.RpcError:
                    new = {"up": False}
                with self.lock:
                    was_up = b["up"]
                    b.update(new)
                if was_up != new["up"]:
                    print(f"[gateway] Barrel {b['id']} {'voltou' if new['up'] else 'caiu'}")
            time.sleep(2)
    
    def Submit(self, request, context):
        """Indexar novo URL: limpa-o, valida-o e entrega-o à Fila (com retry)."""
        url, _ = urldefrag(request.url.strip())
        if not url.startswith(("http://", "https://")):
            return pb.SubmitReply(accepted=False, message="URL inválido (tem de começar por http:// ou https://)")

        delay = 0.5
        for attempt in range(1, 4):                 # tentativas 1, 2 e 3
            try:
                reply = self.queue.Put(pb.PutRequest(urls=[url]), timeout=3)
                if reply.added == 0:
                    return pb.SubmitReply(accepted=True, message=f"{url} já era conhecido")
                return pb.SubmitReply(accepted=True, message=f"{url} adicionado à fila")
            except grpc.RpcError as e:
                print(f"[gateway] Fila falhou ({e.code().name}), tentativa {attempt}/3")
                time.sleep(delay)
                delay *= 2                          # 0.5 s, depois 1 s, depois 2 s
        # 3 tentativas falharam: avisa o Cliente para tentar mais tarde
        context.abort(grpc.StatusCode.UNAVAILABLE, "Fila de URLs indisponível, tenta mais tarde")
    
    def Search(self, request, context):
        """Pesquisa: limpa as palavras e pergunta a um Barrel (com failover). 10 resultados por página."""
        terms = list(dict.fromkeys(normalize_words(request.query)))   # sem repetidas, mantém a ordem
        if not terms:
            return pb.SearchReply()
        result = self._call_barrel("Search", pb.SearchRequest(terms=terms, page=request.page, page_size=10))
        if result is None:
            context.abort(grpc.StatusCode.UNAVAILABLE, "Nenhum Barrel disponível, tenta mais tarde")
        reply, barrel_id, seconds = result
        # TODO (peça 13): registar a pesquisa e o tempo nas estatísticas
        return reply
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
