"""StemTok Studio FastAPI application entrypoint.

Run locally with:
    uvicorn app.main:app --reload --port 8000
(from the backend/ directory)
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.routes import projects, settings
from app.services import project_store

app = FastAPI(
    title="StemTok Studio",
    version="0.1.0",
    description="Local-first audio → TikTok-style stem video generator.",
)

# Allow the Vite dev server (and any localhost port) to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(settings.router)


@app.on_event("startup")
def _startup() -> None:
    config.ensure_dirs()
    project_store.init_db()


@app.get("/")
def root() -> dict:
    return {
        "app": "StemTok Studio",
        "status": "ok",
        "docs": "/docs",
        "ffmpeg": config.ffmpeg_available(),
        "demucs": config.demucs_available(),
    }
