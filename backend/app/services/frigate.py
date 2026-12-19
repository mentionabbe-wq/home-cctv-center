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

    async def latest_jpg(self, camera: str, height: int) -> bytes | None:
        """Snapshot terbaru kamera (JPEG) — None bila Frigate belum punya frame."""
        resp = await self._client.get(f"/api/{camera}/latest.jpg", params={"h": height})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        if not resp.headers.get("content-type", "").startswith("image/"):
            return None
        return resp.content

    async def _json(self, path: str, params: dict[str, Any] | None = None) -> Any:
        resp = await self._client.get(path, params=params, timeout=httpx.Timeout(15.0, connect=3.0))
        resp.raise_for_status()
        return resp.json()

    async def recordings(self, camera: str, after: float, before: float) -> list[dict[str, Any]]:
        """Segmen rekaman (start_time/end_time epoch, motion, objects, segment_size MB)."""
        data = await self._json(f"/api/{camera}/recordings", {"after": after, "before": before})
        return data if isinstance(data, list) else []

    async def recordings_summary(self, camera: str, timezone: str) -> Any:
        return await self._json(f"/api/{camera}/recordings/summary", {"timezone": timezone})

    async def recordings_storage(self) -> dict[str, Any]:
        data = await self._json("/api/recordings/storage")
        return data if isinstance(data, dict) else {}

    async def events(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        data = await self._json("/api/events", params)
        return data if isinstance(data, list) else []

    async def event(self, event_id: str) -> dict[str, Any] | None:
        resp = await self._client.get(f"/api/events/{event_id}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else None

    async def event_image(self, event_id: str, kind: str, height: int) -> bytes | None:
        """kind: 'thumbnail' (kecil, selalu ada) atau 'snapshot' (bila disimpan)."""
        params: dict[str, Any] = {"h": height} if kind == "snapshot" else {}
        if kind == "snapshot":
            params["bbox"] = 1
        resp = await self._client.get(f"/api/events/{event_id}/{kind}.jpg", params=params)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        if not resp.headers.get("content-type", "").startswith("image/"):
            return None
        return resp.content

    def stream_clip(self, camera: str, start: float, end: float) -> Any:
        """Context manager streaming MP4 (dipotong dari rekaman, tanpa transcoding)."""
        return self._client.stream(
            "GET", f"/api/{camera}/start/{start:.3f}/end/{end:.3f}/clip.mp4",
            timeout=httpx.Timeout(300.0, connect=3.0),
        )

    async def save_config(self, yaml_text: str) -> tuple[int, str]:
        """Kirim config ke Frigate: divalidasi Frigate, disimpan, lalu Frigate restart.

        Mengembalikan (status HTTP, pesan). Pesan error Frigate diteruskan apa adanya
        agar pengguna tahu bagian config mana yang ditolak.
        """
        resp = await self._client.post(
            "/api/config/save",
            params={"save_option": "restart"},
            content=yaml_text.encode("utf-8"),
            headers={"Content-Type": "text/plain"},
            timeout=httpx.Timeout(30.0, connect=3.0),
        )
        try:
            body = resp.json()
            message = str(body.get("message", "")) if isinstance(body, dict) else resp.text
        except ValueError:
            message = resp.text
        return resp.status_code, message[:500]

    async def restart(self) -> None:
        resp = await self._client.post("/api/restart", timeout=httpx.Timeout(15.0, connect=3.0))
        resp.raise_for_status()

    # go2rtc bawaan Frigate (diproksikan nginx Frigate di /api/go2rtc/).
    async def go2rtc_add_stream(self, name: str, src: str) -> None:
        resp = await self._client.put("/api/go2rtc/streams", params={"name": name, "src": src})
        resp.raise_for_status()

    async def go2rtc_delete_stream(self, name: str) -> None:
        resp = await self._client.delete("/api/go2rtc/streams", params={"src": name})
        resp.raise_for_status()
