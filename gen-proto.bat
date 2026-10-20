@echo off
REM Gera *_pb2.py e *_pb2_grpc.py a partir de protos\*.proto (correr na raiz do repo)
python -m grpc_tools.protoc -I protos --python_out=. --grpc_python_out=. protos\index.proto protos\googol.proto
