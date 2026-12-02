"""Monta a aplicação FastAPI (MVC):
  controllers/  rotas HTTP e WebSocket (o "C")
  services/     acesso à Gateway e às APIs externas (o "M")
  templates/    páginas HTML Jinja2 (o "V")
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from web.controllers import ai, github, pages, stats_ws

WEB_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Googol")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

app.include_router(pages.router)      # Elemento B
app.include_router(stats_ws.router)   # Elemento B
app.include_router(github.router)     # Elemento A
app.include_router(ai.router)         # Elemento A
