"""Login, sesi, penguncian akun, dan akun admin awal."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import timedelta

from app.core import security
from app.core.timeutil import in_minutes, iso, now_iso, parse_iso, utcnow

log = logging.getLogger(__name__)

MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
# Perpanjangan sesi (sliding) paling sering tiap 5 menit agar tidak menulis DB tiap request.
TOUCH_INTERVAL = timedelta(minutes=5)

ROLES = ("admin", "operator", "viewer")


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    role: str
    must_change_password: bool
    session_hash: str

    def has_role(self, *roles: str) -> bool:
        return self.role in roles


class LoginError(Exception):
    def __init__(self, message: str, locked: bool = False) -> None:
        super().__init__(message)
        self.locked = locked


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT id, username, password_hash, role, is_active, must_change_password,"
        " failed_logins, locked_until FROM users WHERE username = ?",
        (username,),
    ).fetchone()

    if row is None:
        security.verify_password(None, password)  # samakan waktu respons
        raise LoginError("Username atau password salah")

    locked_until = parse_iso(row["locked_until"])
    if locked_until and locked_until > utcnow():
        raise LoginError("Akun terkunci sementara karena terlalu banyak percobaan gagal", locked=True)

    if not security.verify_password(row["password_hash"], password) or not row["is_active"]:
        failed = row["failed_logins"] + 1
        lock = in_minutes(LOCK_MINUTES) if failed >= MAX_FAILED_LOGINS else None
        conn.execute(
            "UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
            (0 if lock else failed, lock, row["id"]),
        )
        if lock:
            raise LoginError(
                f"Terlalu banyak percobaan gagal. Akun dikunci {LOCK_MINUTES} menit", locked=True
            )
        raise LoginError("Username atau password salah")

    updates = ["failed_logins = 0", "locked_until = NULL", "last_login_at = ?"]
    params: list = [now_iso()]
    if security.needs_rehash(row["password_hash"]):
        updates.append("password_hash = ?")
        params.append(security.hash_password(password))
    conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", (*params, row["id"]))
    return row


def create_session(
    conn: sqlite3.Connection, user_id: int, ttl_minutes: int, ip: str | None, user_agent: str | None
) -> str:
    token = security.new_session_token()
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, ip_address, user_agent)"
        " VALUES (?, ?, ?, ?, ?)",
        (security.token_hash(token), user_id, in_minutes(ttl_minutes), ip, (user_agent or "")[:256]),
    )
    return token


def resolve_session(conn: sqlite3.Connection, token: str, ttl_minutes: int) -> CurrentUser | None:
    if not token or len(token) > 128:
        return None
    th = security.token_hash(token)
    row = conn.execute(
        "SELECT s.token_hash, s.expires_at, s.last_seen_at, s.revoked,"
        " u.id, u.username, u.role, u.is_active, u.must_change_password"
        " FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
        (th,),
    ).fetchone()
    if row is None or row["revoked"] or not row["is_active"]:
        return None
    now = utcnow()
    expires = parse_iso(row["expires_at"])
    if expires is None or expires <= now:
        return None
    last_seen = parse_iso(row["last_seen_at"])
    if last_seen is None or now - last_seen >= TOUCH_INTERVAL:
        conn.execute(
            "UPDATE sessions SET last_seen_at = ?, expires_at = ? WHERE token_hash = ?",
            (iso(now), in_minutes(ttl_minutes), th),
        )
    return CurrentUser(
        id=row["id"],
        username=row["username"],
        role=row["role"],
        must_change_password=bool(row["must_change_password"]),
        session_hash=th,
    )


def revoke_session(conn: sqlite3.Connection, session_hash: str) -> None:
    conn.execute("UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (session_hash,))


def revoke_user_sessions(
    conn: sqlite3.Connection, user_id: int, except_hash: str | None = None
) -> None:
    conn.execute(
        "UPDATE sessions SET revoked = 1 WHERE user_id = ? AND token_hash != ?",
        (user_id, except_hash or ""),
    )


def cleanup_sessions(conn: sqlite3.Connection) -> int:
    cur = conn.execute(
        "DELETE FROM sessions WHERE revoked = 1 OR expires_at < ?", (now_iso(),)
    )
    return cur.rowcount


def change_password(conn: sqlite3.Connection, user_id: int, new_password: str) -> None:
    conn.execute(
        "UPDATE users SET password_hash = ?, must_change_password = 0, updated_at = ? WHERE id = ?",
        (security.hash_password(new_password), now_iso(), user_id),
    )


def has_users(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT count(*) FROM users").fetchone()[0] > 0


def bootstrap_admin(conn: sqlite3.Connection, username: str, password: str) -> bool:
    """Buat admin pertama bila belum ada pengguna sama sekali. True bila dibuat."""
    if conn.execute("SELECT count(*) FROM users").fetchone()[0] > 0:
        return False
    problems = security.password_problems(password, username)
    if not password or problems:
        log.error(
            "Belum ada pengguna dan ADMIN_PASSWORD tidak memenuhi syarat (%s). "
            "Isi ADMIN_PASSWORD di .env lalu restart backend.",
            ", ".join(problems) or "kosong",
        )
        return False
    conn.execute(
        "INSERT INTO users (username, password_hash, role, must_change_password)"
        " VALUES (?, ?, 'admin', 1)",
        (username, security.hash_password(password)),
    )
    log.warning("Akun admin awal '%s' dibuat. Wajib ganti password saat login pertama.", username)
    return True


def list_user_sessions(conn: sqlite3.Connection, user_id: int, current_hash: str) -> list[dict]:
    """Sesi aktif milik pengguna. `id` = 16 karakter awal hash token (bukan token)."""
    rows = conn.execute(
        "SELECT token_hash, created_at, last_seen_at, expires_at, ip_address, user_agent"
        " FROM sessions WHERE user_id = ? AND revoked = 0 AND expires_at > ?"
        " ORDER BY last_seen_at DESC",
        (user_id, now_iso()),
    ).fetchall()
    return [{
        "id": r["token_hash"][:16],
        "created_at": r["created_at"],
        "last_seen_at": r["last_seen_at"],
        "ip_address": r["ip_address"],
        "user_agent": r["user_agent"] or "",
        "current": r["token_hash"] == current_hash,
    } for r in rows]


def revoke_user_session_by_id(conn: sqlite3.Connection, user_id: int, session_id: str) -> bool:
    cur = conn.execute(
        "UPDATE sessions SET revoked = 1 WHERE user_id = ? AND substr(token_hash, 1, 16) = ? AND revoked = 0",
        (user_id, session_id),
    )
    return cur.rowcount > 0
