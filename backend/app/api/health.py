"""Endpoint kesehatan.

/api/health        : liveness — dipakai healthcheck Docker; tidak bergantung
                     pada Frigate agar backend tetap hidup saat Frigate restart.
/api/health/ready  : status komponen untuk halaman System Monitoring. Publik,
                     karena itu hanya berisi ok/tidak + keterangan umum
                     (tanpa versi, path, IP, atau angka kapasitas). Detail
                     lengkap tersedia di endpoint berautentikasi (Fase 2+).
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request

from app.core import database
from app.core.config import APP_VERSION
from app.models.system import ComponentStatus, Liveness, Readiness
from app.services.storage import disk_usage

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("", response_model=Liveness)
async def liveness() -> Liveness:
    return Liveness(status="ok", version=APP_VERSION)


@router.get("/ready", response_model=Readiness)
async def readiness(request: Request) -> Readiness:
    settings = request.app.state.settings
    frigate = request.app.state.frigate

    db_ok, frigate_status, usage = await asyncio.gather(
        asyncio.to_thread(database.check, settings.database_path),
        frigate.status(),
        asyncio.to_thread(
            disk_usage,
            settings.recordings_path,
            settings.data_dir,
            settings.storage_warn_percent,
            settings.storage_critical_percent,
        ),
    )

    if not usage.available:
        storage = ComponentStatus(ok=False, detail="Folder rekaman tidak ditemukan")
    elif usage.level == "critical":
        storage = ComponentStatus(ok=False, detail="HDD rekaman hampir penuh")
    elif usage.same_device_as_data:
        storage = ComponentStatus(
            ok=True, detail="Peringatan: rekaman berada di disk yang sama dengan data sistem"
        )
    elif usage.level == "warning":
        storage = ComponentStatus(ok=True, detail="Pemakaian HDD rekaman tinggi")
    else:
        storage = ComponentStatus(ok=True, detail="Normal")

    db = ComponentStatus(ok=db_ok, detail="Normal" if db_ok else "Database bermasalah")
    fr = ComponentStatus(
        ok=frigate_status.reachable,
        detail="Terhubung" if frigate_status.reachable else "Frigate tidak terjangkau",
    )
    all_ok = db.ok and fr.ok and storage.ok
    return Readiness(
        status="ok" if all_ok else "degraded",
        version=APP_VERSION,
        database=db,
        frigate=fr,
        recordings_storage=storage,
    )
