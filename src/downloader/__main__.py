"""Downloader: visita páginas e envia-as aos Barrels.   Responsável: Elemento A

Correr (dentro de src/):  python -m downloader      (vários ao mesmo tempo, em terminais diferentes)
"""
import time
import uuid
from urllib.parse import urldefrag, urljoin

import grpc
import requests
from bs4 import BeautifulSoup

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config
from common.outbox import Outbox
from common.text import normalize_words

# Sem User-Agent a Wikipédia responde 403 
HEADERS = {"User-Agent": "GoogolBot/0.1 (projeto SD FCTUC)"}
FETCH_TIMEOUT = 10


# ---- Elemento A: Downloader ----
def parse_page(url, html):
    # lê a página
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
        try:
            link, _ = urldefrag(urljoin(url, a["href"]))  # junta a parte inicial aos links encontrados (https...), tira o #
        except ValueError:  # link mal formado (ex.: "http://[x"): ignora só este link
            continue
        if link.startswith(("http://", "https://")):  # apenas links web (sem javascript e mailto)
            links.add(link)
    return title, excerpt[:200], words, sorted(links)


def tell_queue(call, request):
    # avisa a Queue; se ela estiver em baixo, não rebenta: o lease expira e o URL volta à fila sozinho
    try:
        call(request, timeout=5)
        return True
    except grpc.RpcError as e:
        print(f"Queue indisponível ({e.code().name}); o lease expira e o URL volta à fila")
        return False


def run():
    # ciclo do Downloader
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
        try:
            reply = queue.Take(pb.TakeRequest(downloader_id=my_id), timeout=5)  # pede tarefa à queue
        except grpc.RpcError as e:  # Queue em baixo: espera e volta a pedir, em vez de rebentar
            print(f"Queue indisponível ({e.code().name}); nova tentativa em 2 s")
            time.sleep(2)
            continue
        if not reply.url:  # fila vazia: espera 1 s e volta a pedir
            time.sleep(1)
            continue
        try:
            resp = requests.get(reply.url, headers=HEADERS, timeout=FETCH_TIMEOUT)  # tenta ir à página
            resp.raise_for_status()  # 404, 500... também conta como erro
        except requests.RequestException as e:
            print(f"Falhou {reply.url}: {e}")
            tell_queue(queue.Fail, pb.LeaseRef(lease_id=reply.lease_id))
            continue
        if "text/html" not in resp.headers.get("Content-Type", ""):  # PDF, imagem...
            print(f"Ignorei {reply.url} (não é HTML)")
            tell_queue(queue.Done, pb.LeaseRef(lease_id=reply.lease_id))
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
            tell_queue(queue.Fail, pb.LeaseRef(lease_id=reply.lease_id))
            continue
        # manda links para a queue (lá, através do seen, serão identificados os novos) e só depois confirma
        if tell_queue(queue.Put, pb.PutRequest(urls=links)):
            tell_queue(queue.Done, pb.LeaseRef(lease_id=reply.lease_id))  # tarefa feita


if __name__ == "__main__":
    run()
