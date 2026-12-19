"""Manajemen pengguna & audit log (khusus admin)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core import database
from app.core.deps import client_ip, get_db, require_admin
from app.core.security import hash_password, password_problems
from app.core.timeutil import now_iso
from app.models.auth import AuditPage, PasswordReset, UserCreate, UserOut, UserUpdate
from app.services import audit
from app.services import auth as auth_service
from app.services.auth import CurrentUser

router = APIRouter(prefix="/api", tags=["users"])

_USER_COLS = "id, username, role, is_active, must_change_password, last_login_at, created_at"


def _row_to_user(row: sqlite3.Row) -> UserOut:
    data = dict(row)
    data["is_active"] = bool(data["is_active"])
    data["must_change_password"] = bool(data["must_change_password"])
    return UserOut(**data)


def _get_user(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    row = conn.execute(f"SELECT {_USER_COLS} FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pengguna tidak ditemukan")
    return row


def _active_admins(conn: sqlite3.Connection, excluding: int | None = None) -> int:
    return conn.execute(
        "SELECT count(*) FROM users WHERE role = 'admin' AND is_active = 1 AND id != ?",
        (excluding or 0,),
    ).fetchone()[0]


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: CurrentUser = Depends(require_admin), conn: sqlite3.Connection = Depends(get_db)
) -> list[UserOut]:
    rows = conn.execute(f"SELECT {_USER_COLS} FROM users ORDER BY username").fetchall()
    return [_row_to_user(r) for r in rows]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> UserOut:
    problems = password_problems(body.password, body.username)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Password " + ", ".join(problems))
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role, must_change_password)"
            " VALUES (?, ?, ?, 1)",
            (body.username, hash_password(body.password), body.role),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username sudah dipakai") from None
    audit.record(conn, "user.create", user_id=admin.id, username=admin.username,
                 target=body.username, detail={"role": body.role}, ip=client_ip(request))
    return _row_to_user(_get_user(conn, cur.lastrowid))


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> UserOut:
    row = _get_user(conn, user_id)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        return _row_to_user(row)
    demoting = changes.get("role", row["role"]) != "admin" or changes.get("is_active") is False
    if row["role"] == "admin" and demoting and _active_admins(conn, excluding=user_id) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Harus tetap ada minimal satu admin aktif")

    with database.transaction(conn):
        if "role" in changes:
            conn.execute("UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
                         (changes["role"], now_iso(), user_id))
        if "is_active" in changes:
            conn.execute("UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                         (1 if changes["is_active"] else 0, now_iso(), user_id))
            if not changes["is_active"]:
                auth_service.revoke_user_sessions(conn, user_id)
    audit.record(conn, "user.update", user_id=admin.id, username=admin.username,
                 target=row["username"], detail=changes, ip=client_ip(request))
    return _row_to_user(_get_user(conn, user_id))


@router.post("/users/{user_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: int,
    body: PasswordReset,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    row = _get_user(conn, user_id)
    problems = password_problems(body.new_password, row["username"])
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Password " + ", ".join(problems))
    with database.transaction(conn):
        conn.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 1, failed_logins = 0,"
            " locked_until = NULL, updated_at = ? WHERE id = ?",
            (hash_password(body.new_password), now_iso(), user_id),
        )
        auth_service.revoke_user_sessions(conn, user_id)
    audit.record(conn, "user.reset_password", user_id=admin.id, username=admin.username,
                 target=row["username"], ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    request: Request,
    admin: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    row = _get_user(conn, user_id)
    if user_id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tidak bisa menghapus akun sendiri")
    if row["role"] == "admin" and _active_admins(conn, excluding=user_id) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "Harus tetap ada minimal satu admin aktif")
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    audit.record(conn, "user.delete", user_id=admin.id, username=admin.username,
                 target=row["username"], ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/audit", response_model=AuditPage)
def list_audit(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, max_length=64, pattern=r"^[a-z._]*$"),
    _: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> AuditPage:
    items, total = audit.list_entries(conn, limit=limit, offset=offset, action=action)
    return AuditPage(items=items, total=total)
