from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.frigate import FrigateStatus
from app.services.probe import ProbeReport, Step

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO_ROOT / "database" / "migrations"

ADMIN_USER = "admin"
ADMIN_PASS = "Awal-Rahasia-2026"
NEW_ADMIN_PASS = "Kuat-Sekali-9876"
CSRF = {"X-Requested-With": "cctv"}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    recordings = tmp_path / "recordings"
    frigate_dir = tmp_path / "frigate"
    for d in (data, recordings, frigate_dir):
        d.mkdir()
    (frigate_dir / "config.yml").write_text(
        (REPO_ROOT / "frigate" / "config.yml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return Settings(
        secret_key="t" * 48,
        credential_key=base64.urlsafe_b64encode(os.urandom(32)).decode(),
        admin_username=ADMIN_USER,
        admin_password=ADMIN_PASS,
        data_dir=data,
        migrations_dir=MIGRATIONS,
        recordings_path=recordings,
        backup_dir=tmp_path / "backups",
        frigate_config_path=frigate_dir / "config.yml",
        # Port 9 (discard) di localhost: koneksi langsung ditolak -> Frigate "offline".
        frigate_url="http://127.0.0.1:9",
    )


class FakeFrigate:
    """Pengganti FrigateClient: mencatat config yang dikirim."""

    def __init__(self) -> None:
        self.saved: list[str] = []
        self.save_status = 200
        self.save_message = ""
        self.stats_data: dict[str, Any] = {"cameras": {}}
        self.segments: list[dict[str, Any]] = []
        self.summary: Any = []
        self.storage: dict[str, Any] = {}
        self.clip_status = 200
        self.clip_calls: list[tuple[str, float, float]] = []
        self.events_data: list[dict[str, Any]] = []
        self.events_params: dict[str, Any] | None = None

    async def status(self) -> FrigateStatus:
        return FrigateStatus(reachable=True, version="0.18.4-test")

    async def stats(self) -> dict[str, Any]:
        return self.stats_data

    async def save_config(self, text: str) -> tuple[int, str]:
        self.saved.append(text)
        return self.save_status, self.save_message

    async def restart(self) -> None:
        return None

    async def latest_jpg(self, camera: str, height: int) -> bytes | None:
        self.last_snapshot = (camera, height)
        return b"\xff\xd8\xff\xe0fake-jpeg"

    async def recordings(self, camera: str, after: float, before: float) -> list[dict[str, Any]]:
        return [s for s in self.segments if s["end_time"] > after and s["start_time"] < before]

    async def recordings_summary(self, camera: str, timezone: str) -> Any:
        return self.summary

    async def recordings_storage(self) -> dict[str, Any]:
        return self.storage

    async def events(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        self.events_params = params
        return self.events_data

    async def event(self, event_id: str) -> dict[str, Any] | None:
        return next((e for e in self.events_data if e.get("id") == event_id), None)

    async def event_image(self, event_id: str, kind: str, height: int) -> bytes | None:
        return b"\xff\xd8" + kind.encode()

    def stream_clip(self, camera: str, start: float, end: float) -> Any:
        self.clip_calls.append((camera, start, end))
        fake = self

        class _Resp:
            status_code = fake.clip_status
            headers = {"content-length": "8"}

            async def aiter_bytes(self, size: int):
                yield b"mp4-data"

        class _Ctx:
            async def __aenter__(self):
                return _Resp()

            async def __aexit__(self, *a):
                return None

        return _Ctx()

    async def go2rtc_add_stream(self, name: str, src: str) -> None:
        return None

    async def go2rtc_delete_stream(self, name: str) -> None:
        return None

    async def close(self) -> None:
        return None


class FakeProber:
    def __init__(self, success: bool = True) -> None:
        self.success = success
        self.calls = 0

    async def run(self, row: Any, creds: Any) -> ProbeReport:
        self.calls += 1
        if not self.success:
            return ProbeReport(success=False, summary="Path RTSP tidak ditemukan",
                               steps=[Step("rtsp", "RTSP", False, "gagal")])
        return ProbeReport(
            success=True,
            summary="Kamera kompatibel — siap diaktifkan",
            steps=[Step("rtsp_main", "Main stream", True, "ok")],
            discovered={"main_path": "/stream1", "sub_path": "/stream2",
                        "main_resolution": "2304x1296", "sub_resolution": "640x360",
                        "main_codec": "h264", "sub_codec": "h264"},
        )


@pytest.fixture
def fake_frigate() -> FakeFrigate:
    return FakeFrigate()


@pytest.fixture
def fake_prober() -> FakeProber:
    return FakeProber()


@pytest.fixture
def client(settings: Settings, fake_frigate: FakeFrigate, fake_prober: FakeProber) -> Iterator[TestClient]:
    app = create_app(settings, frigate=fake_frigate, prober_factory=lambda state: fake_prober,
                     background=False)
    with TestClient(app) as c:
        yield c


def login(client: TestClient, username: str, password: str) -> Any:
    return client.post("/api/auth/login", json={"username": username, "password": password},
                       headers=CSRF)


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    """Client yang sudah login sebagai admin dan sudah mengganti password awal."""
    assert login(client, ADMIN_USER, ADMIN_PASS).status_code == 200
    r = client.post("/api/auth/change-password", headers=CSRF,
                    json={"current_password": ADMIN_PASS, "new_password": NEW_ADMIN_PASS})
    assert r.status_code == 204, r.text
    return client
