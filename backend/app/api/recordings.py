"""Rekaman, playback & penyimpanan (baca-saja dari Frigate).

Tidak ada endpoint yang menghapus rekaman: penghapusan hanya dilakukan Frigate
sesuai retensi. Video playback (HLS /vod/...) diproksikan nginx dengan
auth_request ke /api/auth/verify-vod; endpoint di sini memberi daftar segmen,
hari, unduhan klip dan ringkasan penyimpanan.
"""

from __future__ import annotations

import asyncio
import sqlite3
import time
from datetime import datetime
from typing import AsyncIterator

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from app.core.deps import client_ip, get_db, require_viewer
from app.services import audit
from app.services import cameras as camera_service
from app.services import recordings as rec
from app.services.auth import CurrentUser
from app.services.storage import disk_usage

router = APIRouter(prefix="/api", tags=["recordings"])

MAX_SEGMENT_WINDOW = 26 * 3600  # satu hari + toleransi pergantian DST
MAX_CLIP_SECONDS = 30 * 60
RECORDING_FRESH_SECONDS = 180  # segmen terakhir < 3 menit = sedang merekam
PLAYBACK_STATUSES = ("active", "disabled")


def _camera(conn: sqlite3.Connection, camera_id: int) -> sqlite3.Row:
    row = camera_service.get_row(conn, camera_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kamera tidak ditemukan")
    if row["status"] not in PLAYBACK_STATUSES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Kamera belum pernah diaktifkan, belum ada rekaman")
    return row


def _frigate_down() -> HTTPException:
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "Frigate tidak terjangkau")


@router.get("/recordings/{camera_id}/segments")
async def segments(
    camera_id: int,
    request: Request,
    after: float = Query(..., gt=0),
    before: float = Query(..., gt=0),
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    if before <= after or before - after > MAX_SEGMENT_WINDOW:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Rentang waktu maksimal 1 hari")
    row = _camera(conn, camera_id)
    try:
        raw = await request.app.state.frigate.recordings(row["slug"], after, before)
    except (httpx.HTTPError, ValueError):
        raise _frigate_down() from None
    return rec.normalize_segments(raw)


@router.get("/recordings/{camera_id}/days")
async def days(
    camera_id: int,
    request: Request,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[str]:
    row = _camera(conn, camera_id)
    tz = request.app.state.settings.tz
    try:
        data = await request.app.state.frigate.recordings_summary(row["slug"], tz)
    except (httpx.HTTPError, ValueError):
        raise _frigate_down() from None
    return rec.days_from_summary(data, tz)


@router.get("/recordings/status")
async def recording_status(
    request: Request,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Status rekaman per kamera: sedang merekam?, segmen terakhir, hari tertua."""
    settings = request.app.state.settings
    frigate = request.app.state.frigate
    now = time.time()
    rows = [r for r in camera_service.list_rows(conn) if r["status"] in PLAYBACK_STATUSES]

    async def one(row: sqlite3.Row) -> dict:
        item = {
            "camera_id": row["id"], "slug": row["slug"], "name": row["name"], "status": row["status"],
            "record_enabled": bool(row["record_enabled"]), "recording": False,
            "last_segment_end": None, "days": None, "oldest_day": None, "error": None,
        }
        try:
            recent = rec.normalize_segments(await frigate.recordings(row["slug"], now - 3600, now + 60))
            summary = await frigate.recordings_summary(row["slug"], settings.tz)
        except (httpx.HTTPError, ValueError):
            item["error"] = "Frigate tidak terjangkau"
            return item
        if recent:
            item["last_segment_end"] = recent[-1]["end"]
            item["recording"] = now - recent[-1]["end"] < RECORDING_FRESH_SECONDS
        day_list = rec.days_from_summary(summary, settings.tz)
        item["days"] = len(day_list)
        item["oldest_day"] = day_list[0] if day_list else None
        return item

    cameras = await asyncio.gather(*(one(r) for r in rows))
    return {"retention_days": settings.retention_days, "cameras": list(cameras)}


@router.get("/recordings/{camera_id}/clip")
async def download_clip(
    camera_id: int,
    request: Request,
    start: float = Query(..., gt=0),
    end: float = Query(..., gt=0),
    user: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> StreamingResponse:
    """Unduh potongan rekaman MP4 (maks 30 menit), dipotong Frigate tanpa transcoding."""
    if end <= start or end - start > MAX_CLIP_SECONDS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Durasi unduhan 1 detik sampai 30 menit")
    row = _camera(conn, camera_id)
    frigate = request.app.state.frigate
    ctx = frigate.stream_clip(row["slug"], start, end)
    try:
        resp = await ctx.__aenter__()
    except httpx.HTTPError:
        raise _frigate_down() from None
    if resp.status_code != 200:
        await ctx.__aexit__(None, None, None)
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tidak ada rekaman pada rentang waktu itu")

    audit.record(conn, "recording.download", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request),
                 detail={"start": start, "end": end})

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in resp.aiter_bytes(256 * 1024):
                yield chunk
        finally:
            await ctx.__aexit__(None, None, None)

    stamp = datetime.fromtimestamp(start).strftime("%Y%m%d-%H%M%S")
    headers = {"Content-Disposition": f'attachment; filename="{row["slug"]}-{stamp}.mp4"'}
    if resp.headers.get("content-length"):
        headers["Content-Length"] = resp.headers["content-length"]
    return StreamingResponse(body(), media_type="video/mp4", headers=headers)


@router.get("/storage")
async def storage(
    request: Request,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    settings = request.app.state.settings
    usage = await asyncio.to_thread(disk_usage, settings.recordings_path, settings.data_dir,
                                    settings.storage_warn_percent, settings.storage_critical_percent)
    disk = usage.to_dict()
    disk.pop("path", None)
    cameras = {r["slug"]: r["name"] for r in camera_service.list_rows(conn)
               if r["status"] in PLAYBACK_STATUSES}
    try:
        frigate_storage = await request.app.state.frigate.recordings_storage()
        reachable = True
    except (httpx.HTTPError, ValueError):
        frigate_storage, reachable = None, False
    summary = rec.storage_summary(disk, frigate_storage, cameras, settings.retention_days)
    summary["frigate_reachable"] = reachable
    summary["thresholds"] = {"warn": settings.storage_warn_percent,
                             "critical": settings.storage_critical_percent}
    return summary
