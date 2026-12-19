from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_liveness_and_readiness(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        live = client.get("/api/health")
        assert live.status_code == 200
        assert live.json()["status"] == "ok"
        assert live.headers["x-content-type-options"] == "nosniff"

        ready = client.get("/api/health/ready").json()
        assert ready["database"]["ok"] is True
        # Frigate tidak berjalan di lingkungan test -> degraded, bukan error.
        assert ready["frigate"]["ok"] is False
        assert ready["status"] == "degraded"
        assert ready["recordings_storage"]["ok"] is True
        # Endpoint publik tidak boleh membocorkan path internal.
        assert str(settings.recordings_path) not in str(ready)

    assert settings.database_path.exists()


def test_stream_verify_denies_without_auth(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/auth/verify").status_code == 401


def test_api_docs_disabled(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
