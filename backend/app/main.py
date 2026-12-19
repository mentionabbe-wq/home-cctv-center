"""HOME CCTV CENTER — aplikasi FastAPI."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import auth, cameras, events, health, recordings, system, users
from app.core import database
from app.core.config import APP_VERSION, Settings, get_settings
from app.core.crypto import CredentialCipher
from app.core.logging import setup_logging
from app.core.secrets_store import ensure_secrets, generate_admin_password
from app.services import auth as auth_service
from app.services.frigate import FrigateClient
from app.services.monitor import BackgroundTasks
from app.services.probe import Go2rtcProbe, Prober

log = logging.getLogger("app")


def default_prober_factory(state: Any) -> Prober:
    return Prober(go2rtc=Go2rtcProbe(state.frigate, state.settings.frigate_rtsp_url))


def create_app(
    settings: Settings | None = None,
    *,
    frigate: Any | None = None,
    prober_factory: Callable[[Any], Prober] | None = None,
    background: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    settings = ensure_secrets(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        applied = database.migrate(settings.database_path, settings.migrations_dir)
        if applied:
            log.info("Migrasi diterapkan: %s", ", ".join(applied))
        with database.session(settings.database_path) as conn:
            password = settings.admin_password
            if not password and not auth_service.has_users(conn):
                password = generate_admin_password(settings)
                log.warning("Akun admin awal: username '%s', password '%s' (juga di %s). "
                            "Wajib diganti saat login pertama.", settings.admin_username, password,
                            settings.data_dir / "ADMIN-PASSWORD-AWAL.txt")
            auth_service.bootstrap_admin(conn, settings.admin_username, password)

        state = app.state
        state.settings = settings
        state.cipher = CredentialCipher(settings.credential_key)
        state.frigate = frigate or FrigateClient(settings.frigate_url)
        state.prober_factory = prober_factory or default_prober_factory
        state.config_lock = asyncio.Lock()
        state.probe_locks = {}
        tasks = BackgroundTasks(state)
        if background:
            tasks.start()
        log.info("HOME CCTV CENTER %s siap", APP_VERSION)
        try:
            yield
        finally:
            await tasks.stop()
            if frigate is None:
                await state.frigate.close()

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

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Ringkas & tanpa mengulang nilai input (bisa berisi password).
        errors = [
            {"field": ".".join(str(p) for p in e.get("loc", [])[1:]) or None,
             "message": str(e.get("msg", "")).removeprefix("Value error, ")}
            for e in exc.errors()
        ]
        return JSONResponse(status_code=422,
                            content={"detail": errors[0]["message"] if errors else "Input tidak valid",
                                     "errors": errors})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Jangan pernah mengirim stack trace / detail internal ke klien.
        log.exception("Error tak tertangani pada %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Terjadi kesalahan pada server"})

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(cameras.router)
    app.include_router(system.router)
    app.include_router(recordings.router)
    app.include_router(events.router)
    return app
