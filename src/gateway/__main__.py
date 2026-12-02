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
from collections import Counter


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
        
        # estatísticas (peça 13)
        self.stats_cond = threading.Condition()   # a "campainha": acorda quem espera por estatísticas novas
        self.stats_version = 0                    # sobe sempre que alguma estatística muda
        self.queries = Counter()                  # pesquisa -> nº de vezes
        self.times = {}                           # barrel_id -> [nº de pesquisas, soma dos tempos em s]
        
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
                    old = {k: b[k] for k in new}
                    b.update(new)
                if old != new:                     # mudou alguma coisa nesta ficha
                    with self.stats_cond:
                        self._stats_changed()
                if old["up"] != new["up"]:
                    print(f"[gateway] Barrel {b['id']} {'voltou' if new['up'] else 'caiu'}")
            time.sleep(2)
    
    def _stats_changed(self):
        """Algo mudou: sobe a versão e toca a campainha. Quem chama tem de ter o self.stats_cond."""
        self.stats_version += 1
        self.stats_cond.notify_all()

    def _record_search(self, query, barrel_id, seconds):
        """Regista uma pesquisa: conta-a para o top 10 e soma o tempo ao Barrel que respondeu."""
        with self.stats_cond:
            self.queries[query] += 1
            count_total = self.times.setdefault(barrel_id, [0, 0.0])
            count_total[0] += 1
            count_total[1] += seconds
            self._stats_changed()

    def _stats_snapshot(self):
        """Fotografia das estatísticas no formato do contrato. Quem chama tem de ter o self.stats_cond."""
        top = [pb.QueryCount(query=q, count=c) for q, c in self.queries.most_common(10)]
        with self.lock:
            fichas = [dict(b) for b in self.barrels]
        barrels = []
        for b in fichas:
            count, total = self.times.get(b["id"], (0, 0.0))
            avg_tenths = (total / count) * 10 if count else 0.0     # segundos -> décimas de segundo
            barrels.append(pb.BarrelStat(id=b["id"], address=b["address"], up=b["up"], state=b["state"],
                                         pages=b["pages"], words=b["words"],
                                         avg_response_tenths=round(avg_tenths, 2), searches=count))
        return pb.Stats(version=self.stats_version, top_queries=top, barrels=barrels)



    
    def Submit(self, request, context):
        """Indexar novo URL: limpa-o, valida-o e entrega-o à Fila (com retry)."""
        url, _ = urldefrag(request.url.strip())
        if not url.startswith(("http://", "https://")):
            return pb.SubmitReply(accepted=False, message="URL inválido (tem de começar por http:// ou https://)")

        delay = 0.5
        for attempt in range(1, 4):                 # tentativas 1, 2 e 3
            try:
                # priority: o URL do utilizador passa à frente dos links descobertos
                reply = self.queue.Put(pb.PutRequest(urls=[url], priority=True), timeout=3)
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
        # "sol lua" e "lua sol" são a mesma pesquisa: ordenamos as palavras para contarem juntas
        self._record_search(" ".join(sorted(terms)), barrel_id, seconds)        
        return reply
    
    def Inbound(self, request, context):
        """Páginas que apontam para um URL: pergunta a um Barrel, com failover (como o Search)."""
        url, _ = urldefrag(request.url.strip())
        result = self._call_barrel("Inbound", pb.InboundRequest(url=url, page=request.page, page_size=10))
        if result is None:
            context.abort(grpc.StatusCode.UNAVAILABLE, "Nenhum Barrel disponível, tenta mais tarde")
        reply, _, _ = result
        return reply
   
    def WatchStats(self, request, context):
        """Stream de estatísticas: envia logo o estado atual e depois só quando algo muda."""
        seen = -1                                  # ainda não vi nenhuma versão → envia já a atual
        while context.is_active():                 # enquanto o Cliente estiver ligado
            with self.stats_cond:
                changed = self.stats_cond.wait_for(lambda: self.stats_version != seen, timeout=1)
                if not changed:
                    continue                       # 1 s sem mudanças: volta a confirmar se o Cliente está lá
                stats = self._stats_snapshot()
                seen = stats.version
            yield stats

def serve():
    cfg = config.load()
    port = config.port_of(cfg["gateway"])
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=32))    
    pb_grpc.add_GatewayServicer_to_server(GatewayServicer(cfg), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    server.start()
    print(f"Gateway a correr no porto {port}")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
