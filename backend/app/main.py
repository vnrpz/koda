"""Точка входу застосунку KODA (FastAPI)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__
from .api import auth, documents, reference, reports
from .config import settings
from .database import SessionLocal, init_db

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "web" / "templates"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.seed_on_startup:
        from .seed.demo import seed_all

        db = SessionLocal()
        try:
            seed_all(db)
        finally:
            db.close()
    yield


app = FastAPI(
    title="KODA — облік та керування фінансами",
    description="Українська хмарна платформа обліку. Повна заміна 1С.",
    version=__version__,
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(reference.router)
app.include_router(documents.router)
app.include_router(reports.router)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "web" / "static")), name="static")


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": __version__}


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "version": __version__})
