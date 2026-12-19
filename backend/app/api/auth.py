"""Autentikasi: login, logout, profil, ganti password, dan verifikasi stream.

Sesi = cookie HttpOnly + SameSite=Strict berisi token acak; DB hanya menyimpan
hash token. /verify dipanggil nginx (auth_request) untuk setiap koneksi live
stream: harus login DAN nama stream (?src=) milik kamera aktif.
"""

from __future__ import annotations

import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.core import database, security
from app.core.config import Settings
from app.core.secrets_store import remove_admin_password_file
from app.core.deps import (
    SESSION_COOKIE,
    client_ip,
    csrf_protect,
    current_user,
    current_user_allow_password_change,
    get_db,
    get_settings_dep,
)
from app.core.security import password_problems, verify_password
from app.models.auth import ChangePasswordRequest, LoginRequest, MeOut
from app.services import audit
from app.services import auth as auth_service
from app.services import cameras as camera_service
from app.services.auth import CurrentUser, LoginError

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


@router.post("/login", response_model=MeOut, dependencies=[Depends(csrf_protect)])
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> MeOut:
    ip = client_ip(request)
    try:
        row = auth_service.authenticate(conn, body.username, body.password)
    except LoginError as exc:
        audit.record(conn, "auth.login", username=body.username[:64], ip=ip, success=False,
                     detail={"reason": "locked" if exc.locked else "invalid"})
        raise HTTPException(
            status.HTTP_423_LOCKED if exc.locked else status.HTTP_401_UNAUTHORIZED, str(exc)
        ) from None

    # Sesi lama dari browser yang sama (cookie yang akan ditimpa) langsung dicabut,
    # supaya tidak ada sesi yatim yang tetap berlaku sampai kedaluwarsa.
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        auth_service.revoke_session(conn, security.token_hash(old))
    token = auth_service.create_session(
        conn, row["id"], settings.session_ttl_minutes, ip, request.headers.get("user-agent")
    )
    _set_cookie(response, token, settings)
    audit.record(conn, "auth.login", user_id=row["id"], username=row["username"], ip=ip)
    return MeOut(
        id=row["id"],
        username=row["username"],
        role=row["role"],
        must_change_password=bool(row["must_change_password"]),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(csrf_protect)])
def logout(
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user_allow_password_change),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    auth_service.revoke_session(conn, user.session_hash)
    audit.record(conn, "auth.logout", user_id=user.id, username=user.username, ip=client_ip(request))
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(SESSION_COOKIE, path="/")
    return resp


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser = Depends(current_user_allow_password_change)) -> MeOut:
    return MeOut(id=user.id, username=user.username, role=user.role,
                 must_change_password=user.must_change_password)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT,
             dependencies=[Depends(csrf_protect)])
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    user: CurrentUser = Depends(current_user_allow_password_change),
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
    ip = client_ip(request)
    if row is None or not verify_password(row["password_hash"], body.current_password):
        audit.record(conn, "auth.password_change", user_id=user.id, username=user.username,
                     ip=ip, success=False)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password lama salah")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password baru harus berbeda")
    problems = password_problems(body.new_password, user.username)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Password baru " + ", ".join(problems))
    with database.transaction(conn):
        auth_service.change_password(conn, user.id, body.new_password)
        # Sesi lain (perangkat lain) dicabut; sesi ini tetap.
        auth_service.revoke_user_sessions(conn, user.id, except_hash=user.session_hash)
    audit.record(conn, "auth.password_change", user_id=user.id, username=user.username, ip=ip)
    if user.username == settings.admin_username:
        remove_admin_password_file(settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/verify", status_code=status.HTTP_204_NO_CONTENT)
def verify_stream_access(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    """Dipanggil nginx untuk /live/(mse|webrtc)/api/ws?src=<stream>."""
    user = auth_service.resolve_session(
        conn, request.cookies.get(SESSION_COOKIE, ""), settings.session_ttl_minutes
    )
    if user is None or user.must_change_password:
        return Response(status_code=status.HTTP_401_UNAUTHORIZED)

    original = request.headers.get("x-original-uri", "")
    query = parse_qs(urlsplit(original).query)
    sources = query.get("src", [])
    if len(sources) != 1 or sources[0] not in camera_service.active_stream_names(conn):
        return Response(status_code=status.HTTP_403_FORBIDDEN)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_VOD_RE = re.compile(r"^/vod/([a-z0-9][a-z0-9_]{1,39})/start/(\d+(?:\.\d+)?)/end/(\d+(?:\.\d+)?)/[A-Za-z0-9._-]+$")
MAX_VOD_WINDOW = 3 * 3600


@router.get("/verify-vod", status_code=status.HTTP_204_NO_CONTENT)
def verify_vod_access(
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> Response:
    """Dipanggil nginx untuk playback HLS /vod/<kamera>/start/<t>/end/<t>/<file>.

    Hanya kamera yang terdaftar (aktif/nonaktif) dan rentang maksimal 3 jam;
    endpoint Frigate lain di bawah /vod tidak bisa dijangkau lewat pola ini.
    """
    user = auth_service.resolve_session(
        conn, request.cookies.get(SESSION_COOKIE, ""), settings.session_ttl_minutes
    )
    if user is None or user.must_change_password:
        return Response(status_code=status.HTTP_401_UNAUTHORIZED)
    path = urlsplit(request.headers.get("x-original-uri", "")).path
    m = _VOD_RE.match(path)
    if not m or ".." in path:
        return Response(status_code=status.HTTP_403_FORBIDDEN)
    slug, start, end = m.group(1), float(m.group(2)), float(m.group(3))
    if end <= start or end - start > MAX_VOD_WINDOW:
        return Response(status_code=status.HTTP_403_FORBIDDEN)
    row = conn.execute("SELECT status FROM cameras WHERE slug = ?", (slug,)).fetchone()
    if row is None or row["status"] not in ("active", "disabled"):
        return Response(status_code=status.HTTP_403_FORBIDDEN)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_SESSION_ID_RE = re.compile(r"^[0-9a-f]{16}$")


@router.get("/sessions")
def my_sessions(
    user: CurrentUser = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    """Perangkat yang sedang login dengan akun ini."""
    return auth_service.list_user_sessions(conn, user.id, user.session_hash)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_my_session(
    session_id: str,
    request: Request,
    user: CurrentUser = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    if not _SESSION_ID_RE.match(session_id) or user.session_hash.startswith(session_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Gunakan tombol Keluar untuk sesi ini")
    if not auth_service.revoke_user_session_by_id(conn, user.id, session_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sesi tidak ditemukan")
    audit.record(conn, "auth.session_revoke", user_id=user.id, username=user.username,
                 target=session_id, ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sessions/revoke-others", status_code=status.HTTP_204_NO_CONTENT)
def revoke_other_sessions(
    request: Request,
    user: CurrentUser = Depends(current_user),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    """Keluarkan semua perangkat lain (mis. HP hilang)."""
    auth_service.revoke_user_sessions(conn, user.id, except_hash=user.session_hash)
    audit.record(conn, "auth.session_revoke", user_id=user.id, username=user.username,
                 target="others", ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
