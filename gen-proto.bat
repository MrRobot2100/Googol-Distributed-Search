@echo off
REM Gera googol_pb2.py e googol_pb2_grpc.py dentro de src\ (correr na raiz do repo)
python -m grpc_tools.protoc -I protos --python_out=src --grpc_python_out=src protos\googol.proto
