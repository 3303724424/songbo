"""五音颂钵体验系统 · FastAPI 入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8005
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import APP_NAME, __version__
from .api.routes import router
from .api.mini import router as mini_router

STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title=APP_NAME, version=__version__)
app.include_router(router)
app.include_router(mini_router)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/admin", include_in_schema=False)
def admin():
    return FileResponse(STATIC / "admin.html")

