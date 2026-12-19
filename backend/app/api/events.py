"""Riwayat deteksi: event objek dari Frigate + periode gerakan dari rekaman."""

from __future__ import annotations

import sqlite3
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core.deps import get_db, require_viewer
from app.models.cameras import DETECT_LABELS
from app.services import cameras as camera_service
from app.services import events as event_service
from app.services import recordings as rec
from app.services.auth import CurrentUser

router = APIRouter(prefix="/api/events", tags=["events"])

MAX_WINDOW = 26 * 3600
Category = Literal["all", "person", "vehicle", "animal"]


def _names(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["slug"]: r["name"] for r in camera_service.list_rows(conn)
            if r["status"] in ("active", "disabled")}


def _camera_slug(conn: sqlite3.Connection, camera_id: int) -> str:
    row = camera_service.get_row(conn, camera_id)
    if row is None or row["status"] not in ("active", "disabled"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kamera tidak ditemukan")
    return row["slug"]


def _down() -> HTTPException:
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "Frigate tidak terjangkau")


@router.get("")
async def list_events(
    request: Request,
    camera_id: int | None = Query(None),
    category: Category = Query("all"),
    after: float | None = Query(None, gt=0),
    before: float | None = Query(None, gt=0),
    limit: int = Query(50, ge=1, le=200),
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    names = _names(conn)
    if not names:
        return []
    cams = [_camera_slug(conn, camera_id)] if camera_id is not None else sorted(names)
    labels = (DETECT_LABELS[category] if category != "all"
              else [label for group in DETECT_LABELS.values() for label in group])
    params: dict = {"cameras": ",".join(cams), "labels": ",".join(labels), "limit": limit,
                    "include_thumbnails": 0}
    if after:
        params["after"] = after
    if before:
        params["before"] = before
    try:
        raw = await request.app.state.frigate.events(params)
    except (httpx.HTTPError, ValueError):
        raise _down() from None
    out = [e for e in (event_service.normalize_event(ev, names) for ev in raw) if e]
    out.sort(key=lambda e: e["start"], reverse=True)
    return out[:limit]


@router.get("/motion")
async def motion(
    request: Request,
    camera_id: int = Query(...),
    after: float = Query(..., gt=0),
    before: float = Query(..., gt=0),
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    if before <= after or before - after > MAX_WINDOW:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Rentang waktu maksimal 1 hari")
    slug = _camera_slug(conn, camera_id)
    try:
        raw = await request.app.state.frigate.recordings(slug, after, before)
    except (httpx.HTTPError, ValueError):
        raise _down() from None
    periods = event_service.motion_periods(rec.normalize_segments(raw))
    return sorted(periods, key=lambda p: p["start"], reverse=True)


async def _image(request: Request, conn: sqlite3.Connection, event_id: str, kind: str, h: int) -> Response:
    if not event_service.EVENT_ID_RE.match(event_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event tidak ditemukan")
    frigate = request.app.state.frigate
    try:
        ev = await frigate.event(event_id)
        # Hanya event milik kamera yang terdaftar di aplikasi.
        if ev is None or ev.get("camera") not in _names(conn):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Event tidak ditemukan")
        data = await frigate.event_image(event_id, kind, h)
    except (httpx.HTTPError, ValueError):
        raise _down() from None
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gambar event tidak tersedia")
    return Response(content=data, media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{event_id}/thumbnail")
async def thumbnail(event_id: str, request: Request, _: CurrentUser = Depends(require_viewer),
                    conn: sqlite3.Connection = Depends(get_db)) -> Response:
    return await _image(request, conn, event_id, "thumbnail", 175)


@router.get("/{event_id}/snapshot")
async def snapshot(event_id: str, request: Request, h: int = Query(720, ge=120, le=1440),
                   _: CurrentUser = Depends(require_viewer),
                   conn: sqlite3.Connection = Depends(get_db)) -> Response:
    return await _image(request, conn, event_id, "snapshot", h)
