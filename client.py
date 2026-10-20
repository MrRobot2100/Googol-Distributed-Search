
import grpc
from google.protobuf import empty_pb2
import index_pb2
import index_pb2_grpc

SERVER = "localhost:8183"  # muda para o IP do servidor para testar em 2 PCs


def run():
    channel = grpc.insecure_channel(SERVER)
    stub = index_pb2_grpc.IndexStub(channel)
    # TODO (passo 9): ciclo com input()
    #   - se começa por http: ou https: -> stub.putNew(index_pb2.PutNewRequest(url=...))
    #   - senão -> stub.searchWord(index_pb2.SearchWordRequest(word=...)) e imprimir os URLs
    #   - apanhar grpc.RpcError para o cliente não rebentar se o servidor cair


if __name__ == "__main__":
    run()
