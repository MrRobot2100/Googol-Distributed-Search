"""Client: interface de consola do Googol (DESIGN §8).   Responsável: Elemento B

Fala só com a Gateway.
Correr (dentro de src/):  python -m client
"""
import grpc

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

def index_url(gateway):
    """Opção 1: pede um URL e manda-o à Gateway para ser indexado."""
    url = input("URL a indexar: ").strip()
    reply = gateway.Submit(pb.SubmitRequest(url=url), timeout=15)
    print(reply.message)


def search(gateway):
    """Opção 2: pesquisa e mostra os resultados de 10 em 10, com n/p para mudar de página."""
    query = input("Pesquisa: ").strip()
    page = 0
    while True:
        reply = gateway.Search(pb.GwSearchRequest(query=query, page=page), timeout=10)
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
            else:
                print("Opção ainda não disponível ou inválida")
        except grpc.RpcError as e:
            print(f"Erro: {e.details()} (a Gateway está ligada?)")


if __name__ == "__main__":
    run()
