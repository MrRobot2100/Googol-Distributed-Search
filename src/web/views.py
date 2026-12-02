"""Motor de templates partilhado (Jinja2, o equivalente Python do Thymeleaf)."""
from pathlib import Path

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")
