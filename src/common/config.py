"""Lê o config.json da raiz do repositório (endereços e portos de cada processo)."""
import json
import os
from pathlib import Path

# config.json fica na raiz do repo; GOOGOL_CONFIG permite usar outro (ex.: testes em 2 PCs)
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config.json"


def load():
    path = Path(os.environ.get("GOOGOL_CONFIG", DEFAULT_PATH))
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def barrel_address(cfg, barrel_id):
    for b in cfg["barrels"]:
        if b["id"] == barrel_id:
            return b["address"]
    raise KeyError(f"Barrel '{barrel_id}' não está no config.json")


def port_of(address):
    """'localhost:50061' -> 50061"""
    return int(address.rsplit(":", 1)[1])


# ---- Elemento A: segredos das APIs REST (Meta 2) ----
# segredos.json fica na raiz do repo e NÃO vai para o git (.gitignore)
SECRETS_PATH = Path(__file__).resolve().parents[2] / "segredos.json"


def load_secrets():
    # lê os segredos
    path = Path(os.environ.get("GOOGOL_SEGREDOS", SECRETS_PATH))
    if not path.exists():
        raise FileNotFoundError("Falta o segredos.json: copiar o segredos.example.json e preencher")
    with open(path, encoding="utf-8") as f:
        return json.load(f)
