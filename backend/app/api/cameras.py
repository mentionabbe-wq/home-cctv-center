"""API kamera + alur onboarding.

Alur: POST /cameras (draft) -> POST /cameras/{id}/test (tested bila lulus)
      -> POST /cameras/{id}/activate (active: ditulis ke config Frigate).
Mengubah data koneksi mengembalikan kamera ke draft (wajib uji ulang).
Kredensial hanya diterima, tidak pernah dikembalikan.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core.deps import client_ip, get_db, require_admin, require_operator, require_viewer
from app.core.crypto import CredentialError
from app.models.cameras import (
    ApplyResult,
    CameraActionResult,
    CameraCreate,
    CameraOut,
    CameraUpdate,
)
from app.services import audit
from app.services import cameras as camera_service
from app.services import frigate_config
from app.services.auth import CurrentUser
from app.services.cameras import CameraNotFound

router = APIRouter(prefix="/api/cameras", tags=["cameras"])


def _row_or_404(conn: sqlite3.Connection, camera_id: int) -> sqlite3.Row:
    try:
        return camera_service.get_row(conn, camera_id)
    except CameraNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Kamera tidak ditemukan") from None


async def apply_config(request: Request, conn: sqlite3.Connection) -> ApplyResult:
    state = request.app.state
    async with state.config_lock:
        outcome = await frigate_config.apply(
            conn, state.cipher, state.frigate, state.settings.frigate_config_path,
            state.settings.retention_days,
        )
    return ApplyResult(applied=outcome.applied, method=outcome.method, message=outcome.message)


@router.get("", response_model=list[CameraOut])
def list_cameras(
    _: CurrentUser = Depends(require_viewer), conn: sqlite3.Connection = Depends(get_db)
) -> list[CameraOut]:
    return [camera_service.to_out(conn, r) for r in camera_service.list_rows(conn)]


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(
    camera_id: int,
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> CameraOut:
    return camera_service.to_out(conn, _row_or_404(conn, camera_id))


@router.get("/{camera_id}/snapshot")
async def camera_snapshot(
    camera_id: int,
    request: Request,
    h: int = Query(360, ge=120, le=1080),
    _: CurrentUser = Depends(require_viewer),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    """Gambar terbaru kamera aktif (fallback live view & thumbnail), diproksikan dari Frigate."""
    row = _row_or_404(conn, camera_id)
    if row["status"] != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Kamera belum aktif")
    try:
        data = await request.app.state.frigate.latest_jpg(row["slug"], h)
    except httpx.HTTPError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Frigate tidak terjangkau") from None
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Belum ada gambar dari kamera")
    return Response(content=data, media_type="image/jpeg")


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def create_camera(
    body: CameraCreate,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> CameraOut:
    try:
        camera_id = camera_service.create(conn, request.app.state.cipher, body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    row = camera_service.get_row(conn, camera_id)
    audit.record(conn, "camera.create", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request),
                 detail={"name": body.name, "brand": body.brand, "source_type": body.source_type,
                         "host": body.host})
    return camera_service.to_out(conn, row)


@router.patch("/{camera_id}", response_model=CameraActionResult)
async def update_camera(
    camera_id: int,
    body: CameraUpdate,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> CameraActionResult:
    before = _row_or_404(conn, camera_id)
    try:
        changed, connection_changed = camera_service.update(
            conn, request.app.state.cipher, camera_id, body
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None

    result: ApplyResult | None = None
    frigate_relevant = (changed & {"record_enabled", "detect_enabled", "detect_objects", "name"}
                        or connection_changed)
    if before["status"] == "active" and frigate_relevant:
        result = await apply_config(request, conn)
    audit.record(conn, "camera.update", user_id=user.id, username=user.username,
                 target=before["slug"], ip=client_ip(request),
                 detail={"fields": sorted(changed), "retest_required": connection_changed})
    return CameraActionResult(
        camera=camera_service.to_out(conn, camera_service.get_row(conn, camera_id)), frigate=result
    )


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_camera(
    camera_id: int,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> Response:
    row = _row_or_404(conn, camera_id)
    conn.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
    detail = {"name": row["name"], "recordings_kept": True}
    if row["status"] == "active":
        result = await apply_config(request, conn)
        detail["frigate"] = result.message
    # Rekaman lama kamera ini TIDAK dihapus; dibersihkan Frigate sesuai retensi.
    audit.record(conn, "camera.delete", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request), detail=detail)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{camera_id}/test")
async def test_camera(
    camera_id: int,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    state = request.app.state
    row = _row_or_404(conn, camera_id)
    lock = state.probe_locks.setdefault(camera_id, asyncio.Lock())
    if lock.locked():
        raise HTTPException(status.HTTP_409_CONFLICT, "Uji kamera ini sedang berjalan")
    async with lock:
        try:
            creds = camera_service.credentials(row, state.cipher)
        except CredentialError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
        report = await state.prober_factory(state).run(row, creds)

    result = report.to_result()
    camera_service.save_test_result(conn, camera_id, result, report.success, report.discovered)
    audit.record(conn, "camera.test", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request), success=report.success,
                 detail={"summary": report.summary})
    return {
        "camera": camera_service.to_out(conn, camera_service.get_row(conn, camera_id)).model_dump(),
        "report": result,
    }


@router.post("/{camera_id}/activate", response_model=CameraActionResult)
async def activate_camera(
    camera_id: int,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> CameraActionResult:
    row = _row_or_404(conn, camera_id)
    if row["status"] == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Kamera sudah aktif")
    last = json.loads(row["last_test_result"]) if row["last_test_result"] else {}
    passed = row["status"] == "tested" or (row["status"] == "disabled" and last.get("success") is True)
    if not passed:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Kamera harus lulus uji kompatibilitas sebelum diaktifkan")

    previous = row["status"]
    camera_service.set_status(conn, camera_id, "active")
    result = await apply_config(request, conn)
    if not result.applied:
        camera_service.set_status(conn, camera_id, previous)
        audit.record(conn, "camera.activate", user_id=user.id, username=user.username,
                     target=row["slug"], ip=client_ip(request), success=False,
                     detail={"frigate": result.message})
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, result.message)
    audit.record(conn, "camera.activate", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request), detail={"frigate": result.message})
    return CameraActionResult(
        camera=camera_service.to_out(conn, camera_service.get_row(conn, camera_id)), frigate=result
    )


@router.post("/{camera_id}/disable", response_model=CameraActionResult)
async def disable_camera(
    camera_id: int,
    request: Request,
    user: CurrentUser = Depends(require_operator),
    conn: sqlite3.Connection = Depends(get_db),
) -> CameraActionResult:
    row = _row_or_404(conn, camera_id)
    if row["status"] != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Hanya kamera aktif yang bisa dinonaktifkan")
    camera_service.set_status(conn, camera_id, "disabled")
    result = await apply_config(request, conn)
    audit.record(conn, "camera.disable", user_id=user.id, username=user.username,
                 target=row["slug"], ip=client_ip(request), detail={"frigate": result.message})
    return CameraActionResult(
        camera=camera_service.to_out(conn, camera_service.get_row(conn, camera_id)), frigate=result
    )


@router.post("/apply-config", response_model=ApplyResult)
async def reapply_config(
    request: Request,
    user: CurrentUser = Depends(require_admin),
    conn: sqlite3.Connection = Depends(get_db),
) -> ApplyResult:
    """Tulis ulang config Frigate dari database (mis. setelah restore atau ubah RETENTION_DAYS)."""
    result = await apply_config(request, conn)
    audit.record(conn, "frigate.config_apply", user_id=user.id, username=user.username,
                 ip=client_ip(request), success=result.applied, detail={"message": result.message})
    return result
