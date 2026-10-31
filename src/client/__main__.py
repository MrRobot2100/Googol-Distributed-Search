"""Client: interface de consola do Googol (DESIGN §8).   Responsável: Elemento B

Fala só com a Gateway.
Correr (dentro de src/):  python -m client
"""
import time

import grpc
from google.protobuf import empty_pb2

import googol_pb2 as pb
import googol_pb2_grpc as pb_grpc
from common import config

MENU = """
1) Indexar URL
2) Pesquisar
3) Ver páginas que apontam para um URL
4) Estatísticas ao vivo
0) Sair
"""


def call(method, request, timeout):
    """Chama um método da Gateway. Se ela estiver em baixo (UNAVAILABLE), espera e tenta
    outra vez, até 3 vezes, para a operação não ficar a meio se a Gateway reiniciar.
    Repetir é seguro: Search e Inbound só leem, e o Submit é idempotente (a Fila ignora repetidos)."""
    for attempt in range(1, 4):
        try:
            return method(request, timeout=timeout)
        except grpc.RpcError as e:
            if e.code() != grpc.StatusCode.UNAVAILABLE or attempt == 3:
                raise
            print(f"  (Gateway indisponível; nova tentativa em {attempt * 2} s...)")
            time.sleep(attempt * 2)


def index_url(gateway):
    """Opção 1: pede um URL e manda-o à Gateway para ser indexado."""
    url = input("URL a indexar: ").strip()
    reply = call(gateway.Submit, pb.SubmitRequest(url=url), 15)
    print(reply.message)


def search(gateway):
    """Opção 2: pesquisa e mostra os resultados de 10 em 10, com s/a para mudar de página."""
    query = input("Pesquisa: ").strip()
    page = 0
    while True:
        reply = call(gateway.Search, pb.GwSearchRequest(query=query, page=page), 10)
        if reply.total == 0:
            print("Sem resultados.")
            return
        pages = (reply.total + 9) // 10                 # nº de páginas, arredondado para cima
        print(f"\n{reply.total} resultados - página {page + 1} de {pages} (respondido pelo {reply.served_by})")
        for i, r in enumerate(reply.results, start=page * 10 + 1):
            print(f"{i}. {r.title}\n   {r.url}\n   {r.snippet}\n   ({r.inbound_count} ligações recebidas)")
        option = input("[s] seguinte  [a] anterior  [Enter] voltar ao menu: ").strip().lower()
        if option == "s" and page + 1 < pages:
            page += 1
        elif option == "a" and page > 0:
            page -= 1
        elif option == "":
            return


def inbound(gateway):
    """Opção 3: páginas que apontam para um URL, de 10 em 10."""
    url = input("URL: ").strip()
    page = 0
    while True:
        reply = call(gateway.Inbound, pb.InboundRequest(url=url, page=page), 10)
        if reply.total == 0:
            print("Nenhuma página conhecida aponta para esse URL.")
            return
        pages = (reply.total + 9) // 10
        print(f"\n{reply.total} páginas apontam para {url} - página {page + 1} de {pages} (respondido pelo {reply.served_by})")
        for i, u in enumerate(reply.urls, start=page * 10 + 1):
            print(f"{i}. {u}")
        option = input("[s] seguinte  [a] anterior  [Enter] voltar ao menu: ").strip().lower()
        if option == "s" and page + 1 < pages:
            page += 1
        elif option == "a" and page > 0:
            page -= 1
        elif option == "":
            return


def show_stats(st):
    """Mostra uma atualização das estatísticas."""
    print(f"\n--- Estatísticas (versão {st.version}) ---")
    print("Top 10 pesquisas:")
    if not st.top_queries:
        print("  (ainda nenhuma)")
    for i, q in enumerate(st.top_queries, start=1):
        print(f"  {i}. {q.query} ({q.count}x)")
    print("Barrels:")
    for b in st.barrels:
        if b.up and b.state == pb.ACTIVE:
            estado = "ativo"
        elif b.up:
            estado = "a sincronizar"
        else:
            estado = "em baixo"
        print(f"  {b.id} ({b.address}): {estado}, {b.pages} páginas, {b.words} palavras, "
              f"tempo médio {b.avg_response_tenths:.1f} décimas de s em {b.searches} pesquisas")


def live_stats(gateway):
    """Opção 4: estatísticas ao vivo (stream WatchStats). A Gateway só envia quando algo muda.
    Se a ligação cair, volta a ligar. Ctrl+C volta ao menu."""
    print("A ver estatísticas ao vivo. Ctrl+C para voltar ao menu.")
    stream = None
    try:
        while True:
            try:
                stream = gateway.WatchStats(empty_pb2.Empty())
                for st in stream:
                    show_stats(st)
                return
            except grpc.RpcError as e:
                if e.code() != grpc.StatusCode.UNAVAILABLE:
                    raise
                print("  (ligação à Gateway perdida; a voltar a ligar em 2 s...)")
                time.sleep(2)
    except KeyboardInterrupt:
        if stream is not None:
            stream.cancel()
        print("\nDe volta ao menu.")


def run():
    cfg = config.load()
    gateway = pb_grpc.GatewayStub(grpc.insecure_channel(cfg["gateway"]))

    while True:
        option = input(MENU + "> ").strip()
        if option == "0":
            break
        try:
            if option == "1":
                index_url(gateway)
            elif option == "2":
                search(gateway)
            elif option == "3":
                inbound(gateway)
            elif option == "4":
                live_stats(gateway)
            else:
                print("Opção inválida")
        except grpc.RpcError as e:
            print(f"Erro: {e.details()} (a Gateway está ligada?)")


if __name__ == "__main__":
    run()
