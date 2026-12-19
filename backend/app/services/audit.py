"""Audit log. Detail disimpan sebagai JSON dan TIDAK PERNAH memuat password."""

from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any

log = logging.getLogger(__name__)

_SENSITIVE = {"password", "new_password", "current_password", "password_enc", "username_enc",
              "extra_enc", "client_secret", "token", "secret"}


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("***" if k.lower() in _SENSITIVE else _scrub(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def record(
    conn: sqlite3.Connection,
    action: str,
    *,
    user_id: int | None = None,
    username: str | None = None,
    target: str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    success: bool = True,
) -> None:
    try:
        conn.execute(
            "INSERT INTO audit_log (user_id, username, action, target, detail, ip_address, success)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                username,
                action,
                target,
                json.dumps(_scrub(detail), ensure_ascii=False) if detail else None,
                ip,
                1 if success else 0,
            ),
        )
    except sqlite3.Error:
        # Kegagalan audit tidak boleh menggagalkan aksi utama, tapi harus terlihat di log.
        log.exception("Gagal menulis audit log untuk aksi %s", action)


def list_entries(
    conn: sqlite3.Connection, *, limit: int, offset: int, action: str | None = None
) -> tuple[list[dict[str, Any]], int]:
    where, params = "", []
    if action:
        where = "WHERE action LIKE ?"
        params.append(action.replace("%", "") + "%")
    total = conn.execute(f"SELECT count(*) FROM audit_log {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT id, ts, user_id, username, action, target, detail, ip_address, success"
        f" FROM audit_log {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()
    items = []
    for r in rows:
        item = dict(r)
        item["detail"] = json.loads(item["detail"]) if item["detail"] else None
        item["success"] = bool(item["success"])
        items.append(item)
    return items, total
