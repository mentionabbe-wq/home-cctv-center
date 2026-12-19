"""Autentikasi.

Fase 1: hanya endpoint verifikasi yang dipakai nginx (`auth_request`) untuk
menjaga proxy live stream /live/. Login & sesi dibangun di Fase 2; sampai
saat itu endpoint ini SELALU menolak (deny-by-default), sehingga stream
kamera tidak pernah bisa dibuka tanpa login.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/verify", status_code=status.HTTP_401_UNAUTHORIZED)
async def verify_stream_access() -> Response:
    return Response(status_code=status.HTTP_401_UNAUTHORIZED)
