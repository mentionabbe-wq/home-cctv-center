"""Status sistem lengkap (perlu login) dan backup konfigurasi (admin)."""

from __future__ import annotations

import asyncio
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse

from app.core.config import APP_VERSION
from app.core.deps import client_ip, get_db, require_admin, require_viewer
from app.services import audit
from app.services import backup as backup_service
from app.services import cameras as camera_service
from app.services import frigate_stats
from app.services import security_check
from app.services.auth import CurrentUser
from app.services.storage import disk_usage

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/status")
async def system_status(
    request: Request,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    settings = request.app.state.settings
    frigate_status, usage = await asyncio.gather(
        request.app.state.frigate.status(),
        asyncio.to_thread(disk_usage, settings.recordings_path, settings.data_dir,
                          settings.storage_warn_percent, settings.storage_critical_percent),
    )
    counts = {"total": 0, "active": 0, "online": 0, "offline": 0, "draft": 0, "disabled": 0}
    for row in camera_service.list_rows(conn):
        counts["total"] += 1
        if row["status"] in ("draft", "tested"):
            counts["draft"] += 1
        elif row["status"] == "disabled":
            counts["disabled"] += 1
        else:
            counts["active"] += 1
            online = conn.execute("SELECT online FROM camera_health WHERE camera_id = ?",
                                  (row["id"],)).fetchone()
            counts["online" if online and online["online"] else "offline"] += 1

    storage = usage.to_dict()
    storage.pop("path", None)
    return {
        "version": APP_VERSION,
        "frigate": {"reachable": frigate_status.reachable, "version": frigate_status.version},
        "cameras": counts,
        "storage": storage,
        "retention_days": settings.retention_days,
        "thresholds": {"warn": settings.storage_warn_percent,
                       "critical": settings.storage_critical_percent},
    }


_ACTIVITY_ACTIONS = ("camera.online", "camera.offline", "camera.activate", "camera.disable",
                     "camera.create", "camera.delete")


@router.get("/activity")
def recent_activity(
    limit: int = Query(15, ge=1, le=50),
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    """Aktivitas kamera terbaru untuk dashboard (tanpa detail sensitif, boleh dilihat viewer)."""
    marks = ",".join("?" * len(_ACTIVITY_ACTIONS))
    rows = conn.execute(
        f"SELECT a.id, a.ts, a.action, a.target, a.username, a.success, c.name AS camera_name"
        f" FROM audit_log a LEFT JOIN cameras c ON c.slug = a.target"
        f" WHERE a.action IN ({marks}) ORDER BY a.id DESC LIMIT ?",
        (*_ACTIVITY_ACTIONS, limit),
    ).fetchall()
    return [{**dict(r), "success": bool(r["success"])} for r in rows]


@router.get("/frigate")
async def frigate_summary(
    request: Request,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    slugs = {r["slug"]: r["name"] for r in camera_service.list_rows(conn, "active")}
    try:
        stats = await request.app.state.frigate.stats()
    except Exception:  # noqa: BLE001 — Frigate mati/restart
        return {"reachable": False}
    return {"reachable": True, **frigate_stats.summarize(stats, slugs)}


@router.get("/security")
def security_status(
    request: Request,
    _: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    return security_check.run(conn, request.app.state.settings, request.headers.get("host"),
                              client_ip(request))


@router.get("/backups")
def list_backups(request: Request, _: CurrentUser = Depends(require_admin)) -> list[dict]:
    return backup_service.list_backups(request.app.state.settings)


@router.post("/backups", status_code=status.HTTP_201_CREATED)
async def create_backup(
    request: Request,
    user: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    path = await asyncio.to_thread(backup_service.create_backup, request.app.state.settings, "manual")
    audit.record(conn, "backup.create", user_id=user.id, username=user.username,
                 target=path.name, ip=client_ip(request))
    return {"name": path.name, "size_bytes": path.stat().st_size}


@router.get("/backups/{name}")
def download_backup(
    name: str,
    request: Request,
    user: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> FileResponse:
    # Nama divalidasi ketat (tidak ada path traversal).
    if not backup_service.is_valid_name(name):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Nama file backup tidak valid")
    path = request.app.state.settings.backup_dir / name
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Backup tidak ditemukan")
    audit.record(conn, "backup.download", user_id=user.id, username=user.username,
                 target=name, ip=client_ip(request))
    return FileResponse(path, media_type="application/gzip", filename=name)
