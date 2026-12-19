"""Dependency FastAPI: koneksi DB, pengguna login, RBAC, dan perlindungan CSRF."""

from __future__ import annotations

import sqlite3
from typing import Callable, Iterator

from fastapi import Depends, HTTPException, Request, status

from app.core import database
from app.core.config import Settings
from app.services import auth as auth_service
from app.services.auth import CurrentUser

SESSION_COOKIE = "cctv_session"
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "cctv"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = database.connect(request.app.state.settings.database_path)
    try:
        yield conn
    finally:
        conn.close()


def client_ip(request: Request) -> str | None:
    # uvicorn --proxy-headers sudah memakai X-Forwarded-For yang DITIMPA nginx.
    return request.client.host if request.client else None


def csrf_protect(request: Request) -> None:
    """Request yang mengubah data wajib membawa header khusus.

    Browser tidak bisa mengirim header kustom lintas-origin tanpa preflight CORS,
    dan backend tidak mengizinkan CORS sama sekali, jadi form/skrip dari situs
    lain tidak bisa memicu aksi atas nama pengguna. Ditambah cookie SameSite=Strict.
    """
    if request.method in _SAFE_METHODS:
        return
    if request.headers.get(CSRF_HEADER, "").lower() != CSRF_VALUE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Header keamanan tidak ada (CSRF)")


def _resolve(request: Request, conn: sqlite3.Connection) -> CurrentUser:
    token = request.cookies.get(SESSION_COOKIE, "")
    user = auth_service.resolve_session(
        conn, token, request.app.state.settings.session_ttl_minutes
    )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Silakan login")
    return user


def current_user_allow_password_change(
    request: Request, conn: sqlite3.Connection = Depends(get_db)
) -> CurrentUser:
    """Pengguna login, termasuk yang masih WAJIB ganti password."""
    return _resolve(request, conn)


def current_user(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
    _csrf: None = Depends(csrf_protect),
) -> CurrentUser:
    user = _resolve(request, conn)
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wajib ganti password terlebih dahulu")
    return user


def require_role(*roles: str) -> Callable[[CurrentUser], CurrentUser]:
    def checker(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Anda tidak punya izin untuk aksi ini")
        return user

    return checker


require_admin = require_role("admin")
require_operator = require_role("admin", "operator")
require_viewer = require_role("admin", "operator", "viewer")
