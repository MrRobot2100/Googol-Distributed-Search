@echo off
REM Gera index_pb2.py e index_pb2_grpc.py a partir de protos\index.proto
python -m grpc_tools.protoc -I protos --python_out=. --grpc_python_out=. protos\index.proto
