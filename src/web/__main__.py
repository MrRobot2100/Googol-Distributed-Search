"""Servidor Web do Googol (Meta 2): FastAPI + Jinja2, cliente gRPC da Gateway.

Correr (dentro de src/):  python -m web      e abrir http://localhost:8000
"""
import uvicorn

from common import config
from web.app import app


def serve():
    cfg = config.load()
    port = config.port_of(cfg.get("web", "localhost:8000"))
    print(f"Servidor Web em http://localhost:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    serve()
