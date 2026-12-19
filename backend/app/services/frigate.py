"""Klien API internal Frigate (port 5000, hanya di jaringan Docker internal).

Port 5000 tidak berautentikasi, karena itu tidak pernah dipublikasikan ke host;
hanya backend (dan proxy live view yang dijaga auth_request) yang memakainya.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FrigateStatus:
    reachable: bool
    version: str | None = None
    error: str | None = None


class FrigateClient:
    def __init__(self, base_url: str, timeout: float = 5.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout, connect=3.0),
            headers={"User-Agent": "home-cctv-center"},
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def status(self) -> FrigateStatus:
        try:
            resp = await self._client.get("/api/version")
            resp.raise_for_status()
            return FrigateStatus(reachable=True, version=resp.text.strip().strip('"'))
        except httpx.HTTPStatusError as exc:
            return FrigateStatus(reachable=False, error=f"HTTP {exc.response.status_code}")
        except httpx.HTTPError as exc:
            # Pesan umum saja: jangan bocorkan detail jaringan internal ke klien.
            log.debug("Frigate tidak terjangkau: %r", exc)
            return FrigateStatus(reachable=False, error=type(exc).__name__)

    async def stats(self) -> dict[str, Any]:
        resp = await self._client.get("/api/stats")
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError("Format /api/stats Frigate tidak dikenal")
        return data
