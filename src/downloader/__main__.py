"""Downloader: visita páginas e envia-as aos Barrels.   Responsável: Elemento A

Correr (dentro de src/):  python -m downloader      (vários ao mesmo tempo, em terminais diferentes)
"""
import time
import threading                
import uuid
from collections import deque    
from urllib.parse import urldefrag, urljoin

import grpc
import requests
from bs4 import BeautifulSoup

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.text import normalize_words

# Sem User-Agent a Wikipédia responde 403 
HEADERS = {"User-Agent": "GoogolBot/0.1 (projeto SD FCTUC)"}
FETCH_TIMEOUT = 10
RETRY_MIN = 0.5  # 1.ª espera antes de reenviar
RETRY_MAX = 5    # espera máxima entre reenvios

class Outbox:
    """Fichas por confirmar para UM Barrel. Uma thread reenvia-as até receber o ACK (Validade, t08)."""

    def __init__(self, barrel_id, stub):
        self.barrel_id = barrel_id
        self.stub = stub
        self.pending = deque()
        self.lock = threading.Lock()
        threading.Thread(target=self._resend_loop, daemon=True).start()

    def add(self, update):
        with self.lock:
            self.pending.append(update)

    def _resend_loop(self):
        delay = RETRY_MIN
        while True:
            with self.lock:
                update = self.pending[0] if self.pending else None  # espreita a 1.ª, sem a tirar
            if update is None:  # nada por entregar
                time.sleep(RETRY_MIN)
                continue
            try:
                self.stub.Apply(update, timeout=5)
                with self.lock:
                    self.pending.popleft()  # recibo recebido: sai da pasta
                print(f"  outbox {self.barrel_id}: entregue #{update.id.seq}")
                delay = RETRY_MIN
            except grpc.RpcError:
                time.sleep(delay)
                delay = min(delay * 2, RETRY_MAX)  # 0,5 → 1 → 2 → 4 → 5 → 5...



def parse_page(url, html):
    """HTML -> (título, citação, palavras, links absolutos)."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else url
    for tag in soup(["script", "style"]):  # é código, não texto da página
        tag.decompose()  # tira todo o script e o style

    excerpt = ""
    for p in soup.find_all("p"):
        excerpt = p.get_text(" ", strip=True)
        if excerpt:  # fica com o 1.º parágrafo que tem texto
            break

    words = normalize_words(soup.get_text(" "))

    links = set()  # evita o mesmo link 2 vezes na mesma página
    for a in soup.find_all("a", href=True):
        link, _ = urldefrag(urljoin(url, a["href"]))  # junta a parte inicial aos links encontrados (https...), tira o #
        if link.startswith(("http://", "https://")):  # apenas links web (sem javascript e mailto)
            links.add(link)
    return title, excerpt[:200], words, sorted(links)


def run():
    cfg = config.load()
    my_id = f"dl-{uuid.uuid4().hex[:8]}"  # novo em cada arranque
    seq = 0  # nº da última ficha deste Downloader
    queue = pb_grpc.UrlQueueStub(grpc.insecure_channel(cfg["queue"]))
    barrels = {
        b["id"]: pb_grpc.BarrelStub(grpc.insecure_channel(b["address"]))
        for b in cfg["barrels"]
    }
    outboxes = {bid: Outbox(bid, stub) for bid, stub in barrels.items()}  # uma pasta por Barrel
    print(f"Downloader {my_id} a arrancar")
    while True:
        reply = queue.Take(pb.TakeRequest(downloader_id=my_id))  # pede tarefa à queue
        if not reply.url:  # fila vazia: espera 1 s e volta a pedir
            time.sleep(1)
            continue
        try:
            resp = requests.get(reply.url, headers=HEADERS, timeout=FETCH_TIMEOUT)  # tenta ir à página
            resp.raise_for_status()  # 404, 500... também conta como erro
        except requests.RequestException as e:
            print(f"Falhou {reply.url}: {e}")
            queue.Fail(pb.LeaseRef(lease_id=reply.lease_id))
            continue
        if "text/html" not in resp.headers.get("Content-Type", ""):  # PDF, imagem...
            print(f"Ignorei {reply.url} (não é HTML)")
            queue.Done(pb.LeaseRef(lease_id=reply.lease_id))
            continue
        print(f"Descarreguei {reply.url} ({len(resp.text)} caracteres)")
        title, excerpt, words, links = parse_page(reply.url, resp.text)
        print(f"  título: {title}")
        print(f"  citação: {excerpt[:80]}...")
        print(f"  {len(words)} palavras, {len(links)} links")
        seq += 1
        update = pb.IndexUpdate(
            id=pb.MsgId(sender=my_id, seq=seq),  # carimbo único de cada ficha
            url=reply.url,
            title=title,
            snippet=excerpt,
            words=sorted(set(words)),  # cada palavra só uma vez
            links=links,
        )
        acked = 0  # quantos Barrels já guardaram esta ficha
        for barrel_id, stub in barrels.items():  # entrega a ficha a cada Barrel
            try:
                ack = stub.Apply(update, timeout=5)  # espera até 5 s pela resposta do barrel
                print(f"  {barrel_id}: ACK (duplicado={ack.duplicate})")
                acked += 1
            except grpc.RpcError as e:
                print(f"  {barrel_id}: falhou ({e.code().name}), fica no outbox")
                outboxes[barrel_id].add(update)
        if acked == 0:  # nenhum Barrel a guardou: a página volta à fila
            queue.Fail(pb.LeaseRef(lease_id=reply.lease_id))
            continue
        queue.Put(pb.PutRequest(urls=links))  # manda links para a queue (lá, através do seen, serão identificados os novos)
        queue.Done(pb.LeaseRef(lease_id=reply.lease_id))  # tarefa feita


if __name__ == "__main__":
    run()
