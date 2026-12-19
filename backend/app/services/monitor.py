"""Tugas latar: deteksi kamera online/offline, pembersihan sesi, backup harian.

Online/offline dibaca dari /api/stats Frigate (camera_fps per kamera). Kamera
dianggap offline bila tidak ada frame selama OFFLINE_AFTER detik. Penyambungan
ulang otomatis dilakukan go2rtc/Frigate sendiri; tugas ini hanya mengamati
dan mencatat perubahan status di audit log.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core import database
from app.core.config import Settings
from app.core.timeutil import now_iso, parse_iso, utcnow
from app.services import audit
from app.services import auth as auth_service
from app.services import backup as backup_service
from app.services import cameras as camera_service

log = logging.getLogger(__name__)

POLL_SECONDS = 15
OFFLINE_AFTER = 30


def camera_fps_from_stats(stats: dict[str, Any], slug: str) -> float | None:
    """Ambil camera_fps; mendukung format lama (kamera di top-level) dan baru (stats['cameras'])."""
    container = stats.get("cameras") if isinstance(stats.get("cameras"), dict) else stats
    cam = container.get(slug) if isinstance(container, dict) else None
    if not isinstance(cam, dict):
        return None
    try:
        return float(cam.get("camera_fps", 0) or 0)
    except (TypeError, ValueError):
        return None


def update_health(settings: Settings, stats: dict[str, Any] | None) -> None:
    with database.session(settings.database_path) as conn:
        now = now_iso()
        for row in camera_service.list_rows(conn, "active"):
            prev = conn.execute(
                "SELECT online, last_online_at FROM camera_health WHERE camera_id = ?", (row["id"],)
            ).fetchone()
            fps = camera_fps_from_stats(stats, row["slug"]) if stats is not None else None

            if stats is None:
                online, detail = False, "Frigate tidak terjangkau"
            elif fps is None:
                online, detail = False, "Kamera belum dimuat Frigate"
            elif fps > 0:
                online, detail = True, None
            else:
                last = parse_iso(prev["last_online_at"]) if prev else None
                grace = last is not None and (utcnow() - last).total_seconds() < OFFLINE_AFTER
                online, detail = grace, None if grace else "Tidak ada gambar dari kamera"

            was_online = bool(prev["online"]) if prev else None
            changed = was_online is None or was_online != online
            conn.execute(
                "INSERT INTO camera_health (camera_id, online, last_online_at, last_change_at, fps, detail)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(camera_id) DO UPDATE SET online = excluded.online,"
                " last_online_at = coalesce(excluded.last_online_at, camera_health.last_online_at),"
                " last_change_at = CASE WHEN ? THEN excluded.last_change_at"
                "                       ELSE camera_health.last_change_at END,"
                " fps = excluded.fps, detail = excluded.detail",
                (row["id"], 1 if online else 0, now if online and fps else None, now,
                 fps, detail, 1 if changed else 0),
            )
            if changed and was_online is not None:
                audit.record(conn, "camera.online" if online else "camera.offline",
                             target=row["slug"], detail={"reason": detail} if detail else None)
                log.info("Kamera %s %s", row["slug"], "ONLINE" if online else f"OFFLINE ({detail})")


class BackgroundTasks:
    def __init__(self, app_state: Any) -> None:
        self.state = app_state
        self._tasks: list[asyncio.Task] = []

    def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self._health_loop(), name="camera-health"),
            asyncio.create_task(self._housekeeping_loop(), name="housekeeping"),
        ]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _health_loop(self) -> None:
        settings: Settings = self.state.settings
        while True:
            try:
                try:
                    stats = await self.state.frigate.stats()
                except Exception:  # noqa: BLE001 — Frigate restart/mati
                    stats = None
                await asyncio.to_thread(update_health, settings, stats)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("Pemantauan kamera gagal")
            await asyncio.sleep(POLL_SECONDS)

    async def _housekeeping_loop(self) -> None:
        """Tiap 10 menit: hapus sesi kedaluwarsa; sekali sehari jam 03:00: backup."""
        settings: Settings = self.state.settings
        tz = ZoneInfo(settings.tz) if settings.tz else None
        last_backup_day: str | None = None
        while True:
            try:
                with database.session(settings.database_path) as conn:
                    auth_service.cleanup_sessions(conn)
                now_local = datetime.now(tz)
                today = now_local.strftime("%Y-%m-%d")
                if now_local.hour == 3 and last_backup_day != today:
                    path = await asyncio.to_thread(backup_service.create_backup, settings, "auto")
                    last_backup_day = today
                    log.info("Backup harian dibuat: %s", path.name)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("Housekeeping gagal")
            await asyncio.sleep(600)
