"""HOME CCTV CENTER — aplikasi FastAPI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, health
from app.core import database
from app.core.config import APP_VERSION, Settings, get_settings
from app.core.logging import setup_logging
from app.services.frigate import FrigateClient

log = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        applied = database.migrate(settings.database_path, settings.migrations_dir)
        if applied:
            log.info("Migrasi diterapkan: %s", ", ".join(applied))
        app.state.settings = settings
        app.state.frigate = FrigateClient(settings.frigate_url)
        log.info("HOME CCTV CENTER %s siap", APP_VERSION)
        try:
            yield
        finally:
            await app.state.frigate.close()

    app = FastAPI(
        title="HOME CCTV CENTER API",
        version=APP_VERSION,
        lifespan=lifespan,
        # Dokumentasi interaktif dimatikan di produksi: mengurangi permukaan serangan.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Jangan pernah mengirim stack trace / detail internal ke klien.
        log.exception("Error tak tertangani pada %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Terjadi kesalahan pada server"})

    app.include_router(health.router)
    app.include_router(auth.router)
    return app
