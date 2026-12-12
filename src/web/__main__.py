"""Servidor Web do Googol (Meta 2): FastAPI + Jinja2, cliente gRPC da Gateway.

Correr (dentro de src/):  python -m web
- Se existirem certs/googol.key e certs/googol.crt (criados pelo gerar-certificado.bat),
  serve em HTTPS: https://localhost:8000 (e os WebSockets passam a wss://).
- Sem certificado, ou com GOOGOL_HTTP=1, serve em HTTP: http://localhost:8000.
"""
import os
from pathlib import Path

import uvicorn

from common import config
from web.app import app

CERTS = Path(__file__).resolve().parents[2] / "certs"
KEY_FILE = CERTS / "googol.key"
CERT_FILE = CERTS / "googol.crt"


# ---- Elemento A: HTTPS ----
# arranca o servidor Web
def serve():
    cfg = config.load()
    port = config.port_of(cfg.get("web", "localhost:8000"))
    https = KEY_FILE.exists() and CERT_FILE.exists() and os.environ.get("GOOGOL_HTTP") != "1"
    if https:
        print(f"Servidor Web em https://localhost:{port}  (certificado autoassinado: o browser avisa)")
        uvicorn.run(app, host="0.0.0.0", port=port,
                    ssl_keyfile=str(KEY_FILE), ssl_certfile=str(CERT_FILE))
    else:
        print(f"Servidor Web em http://localhost:{port}  (sem certs/: correr gerar-certificado.bat para HTTPS)")
        uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    serve()
