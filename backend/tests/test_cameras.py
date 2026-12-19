from __future__ import annotations

import sqlite3

import yaml
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import CSRF, FakeFrigate, FakeProber

CAM_PASS = "p@ss:w/rd#1"


def _create(admin: TestClient, **extra) -> dict:
    body = {"name": "Teras Depan", "brand": "tplink", "host": "192.168.1.21",
            "username": "kamera", "password": CAM_PASS, **extra}
    r = admin.post("/api/cameras", headers=CSRF, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_never_returns_or_stores_plaintext(admin: TestClient, settings: Settings) -> None:
    cam = _create(admin)
    assert cam["slug"] == "teras_depan"
    assert cam["status"] == "draft"
    assert cam["has_credentials"] is True
    assert cam["streams"] == {"main": "teras_depan", "sub": None}
    listing = admin.get("/api/cameras").text
    assert CAM_PASS not in listing and "kamera" not in listing.replace("Kamera", "")

    conn = sqlite3.connect(settings.database_path)
    try:
        row = conn.execute("SELECT username_enc, password_enc FROM cameras").fetchone()
    finally:
        conn.close()
    assert row[0] and row[1] and CAM_PASS not in row[1] and "kamera" not in row[0]


def test_host_validation(admin: TestClient) -> None:
    for host in ("frigate", "8.8.8.8", "127.0.0.1", "169.254.1.1", "192.168.1.1/24"):
        r = admin.post("/api/cameras", headers=CSRF, json={"name": "X", "host": host})
        assert r.status_code == 422, host
    r = admin.post("/api/cameras", headers=CSRF,
                   json={"name": "X", "host": "192.168.1.5", "main_path": "stream1"})
    assert r.status_code == 422


def test_unique_slug(admin: TestClient) -> None:
    a = _create(admin)
    b = _create(admin, host="192.168.1.22")
    assert a["slug"] == "teras_depan" and b["slug"] == "teras_depan_2"


def test_onboarding_flow_and_frigate_config(
    admin: TestClient, fake_frigate: FakeFrigate, fake_prober: FakeProber
) -> None:
    cam = _create(admin)
    cid = cam["id"]

    # Belum diuji -> tidak boleh diaktifkan.
    assert admin.post(f"/api/cameras/{cid}/activate", headers=CSRF).status_code == 409

    r = admin.post(f"/api/cameras/{cid}/test", headers=CSRF)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["report"]["success"] is True
    assert data["camera"]["status"] == "tested"
    assert data["camera"]["main_path"] == "/stream1"
    assert data["camera"]["sub_resolution"] == "640x360"
    assert CAM_PASS not in r.text

    r = admin.post(f"/api/cameras/{cid}/activate", headers=CSRF)
    assert r.status_code == 200, r.text
    assert r.json()["camera"]["status"] == "active"
    assert r.json()["frigate"]["applied"] is True

    cfg = yaml.safe_load(fake_frigate.saved[-1])
    streams = cfg["go2rtc"]["streams"]
    assert streams["teras_depan"] == ["rtsp://kamera:p%40ss%3Aw%2Frd%231@192.168.1.21:554/stream1"]
    assert streams["teras_depan_sub"][0].endswith("/stream2")
    cam_cfg = cfg["cameras"]["teras_depan"]
    roles = {i["path"].rsplit("/", 1)[1]: i["roles"] for i in cam_cfg["ffmpeg"]["inputs"]}
    assert roles == {"teras_depan": ["record"], "teras_depan_sub": ["detect"]}
    assert cam_cfg["detect"]["width"] == 640 and cam_cfg["detect"]["enabled"] is False
    assert "_placeholder" not in cfg["cameras"]
    assert cfg["record"]["continuous"]["days"] == 7
    # Bagian yang tidak dikelola dipertahankan.
    assert cfg["detectors"]["ov"]["type"] == "openvino"

    # Stream yang diizinkan untuk live view.
    ok = admin.get("/api/auth/verify",
                   headers={"X-Original-URI": "/live/mse/api/ws?src=teras_depan_sub"})
    assert ok.status_code == 204
    bad = admin.get("/api/auth/verify",
                    headers={"X-Original-URI": "/live/mse/api/ws?src=lain"})
    assert bad.status_code == 403
    two = admin.get("/api/auth/verify",
                    headers={"X-Original-URI": "/live/mse/api/ws?src=teras_depan&src=x"})
    assert two.status_code == 403

    # Ubah host -> wajib uji ulang, kamera keluar dari Frigate.
    r = admin.patch(f"/api/cameras/{cid}", headers=CSRF, json={"host": "192.168.1.30"})
    assert r.status_code == 200
    assert r.json()["camera"]["status"] == "draft"
    cfg = yaml.safe_load(fake_frigate.saved[-1])
    assert list(cfg["cameras"]) == ["_placeholder"] and cfg["go2rtc"]["streams"] == {}


def test_toggle_detection_reapplies(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cid = _create(admin)["id"]
    admin.post(f"/api/cameras/{cid}/test", headers=CSRF)
    admin.post(f"/api/cameras/{cid}/activate", headers=CSRF)
    n = len(fake_frigate.saved)
    r = admin.patch(f"/api/cameras/{cid}", headers=CSRF, json={"detect_enabled": True})
    assert r.status_code == 200 and r.json()["camera"]["status"] == "active"
    assert len(fake_frigate.saved) == n + 1
    assert yaml.safe_load(fake_frigate.saved[-1])["cameras"]["teras_depan"]["detect"]["enabled"]


def test_activation_rolled_back_when_frigate_rejects(
    admin: TestClient, fake_frigate: FakeFrigate
) -> None:
    cid = _create(admin)["id"]
    admin.post(f"/api/cameras/{cid}/test", headers=CSRF)
    fake_frigate.save_status, fake_frigate.save_message = 400, "cameras.x: invalid"
    r = admin.post(f"/api/cameras/{cid}/activate", headers=CSRF)
    assert r.status_code == 502
    assert "invalid" in r.json()["detail"]
    assert admin.get(f"/api/cameras/{cid}").json()["status"] == "tested"


def test_failed_test_keeps_draft(admin: TestClient, fake_prober: FakeProber) -> None:
    fake_prober.success = False
    cid = _create(admin)["id"]
    r = admin.post(f"/api/cameras/{cid}/test", headers=CSRF)
    assert r.json()["report"]["success"] is False
    assert r.json()["camera"]["status"] == "draft"


def test_disable_and_delete(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cid = _create(admin)["id"]
    admin.post(f"/api/cameras/{cid}/test", headers=CSRF)
    admin.post(f"/api/cameras/{cid}/activate", headers=CSRF)
    r = admin.post(f"/api/cameras/{cid}/disable", headers=CSRF)
    assert r.json()["camera"]["status"] == "disabled"
    # Bisa diaktifkan lagi tanpa uji ulang (hasil uji terakhir lulus).
    assert admin.post(f"/api/cameras/{cid}/activate", headers=CSRF).status_code == 200
    assert admin.delete(f"/api/cameras/{cid}", headers=CSRF).status_code == 204
    assert admin.get(f"/api/cameras/{cid}").status_code == 404
    assert "_placeholder" in yaml.safe_load(fake_frigate.saved[-1])["cameras"]


def test_tapo_and_tuya_sources_require_credentials(admin: TestClient) -> None:
    r = admin.post("/api/cameras", headers=CSRF,
                   json={"name": "Tapo", "host": "192.168.1.40", "source_type": "tapo"})
    assert r.status_code == 422
    r = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Bardi", "brand": "bardi", "host": "192.168.1.41", "source_type": "tuya",
        "tuya": {"mode": "cloud", "host": "openapi.tuyaus.com", "device_id": "abc123"}})
    assert r.status_code == 422
    r = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Bardi", "brand": "bardi", "host": "192.168.1.41", "source_type": "tuya",
        "tuya": {"mode": "cloud", "host": "openapi.tuyaus.com", "device_id": "abc123",
                 "uid": "u1", "client_id": "c1", "client_secret": "rahasia-tuya"}})
    assert r.status_code == 201
    assert r.json()["streams"]["sub"] == "bardi_sub"
    assert "rahasia-tuya" not in r.text


def test_system_status_counts(admin: TestClient) -> None:
    _create(admin)
    s = admin.get("/api/system/status").json()
    assert s["cameras"]["total"] == 1 and s["cameras"]["draft"] == 1
    assert s["frigate"]["reachable"] is True
    assert "path" not in s["storage"]


def test_backup_create_list_download(admin: TestClient) -> None:
    r = admin.post("/api/system/backups", headers=CSRF)
    assert r.status_code == 201
    name = r.json()["name"]
    assert any(b["name"] == name for b in admin.get("/api/system/backups").json())
    assert admin.get(f"/api/system/backups/{name}").status_code == 200
    assert admin.get("/api/system/backups/..%2F..%2Fetc%2Fpasswd").status_code in (400, 404)


def test_detect_objects_roundtrip(admin: TestClient) -> None:
    cam = admin.post("/api/cameras", headers=CSRF, json={"name": "Taman", "host": "192.168.1.90"}).json()
    assert cam["detect_objects"] == ["person", "vehicle"]
    r = admin.patch(f"/api/cameras/{cam['id']}", headers=CSRF,
                    json={"detect_enabled": True, "detect_objects": ["animal", "person"]})
    assert r.status_code == 200
    assert r.json()["camera"]["detect_objects"] == ["person", "animal"]
    assert r.json()["camera"]["status"] == "draft"  # bukan field koneksi: tidak perlu uji ulang
    bad = admin.patch(f"/api/cameras/{cam['id']}", headers=CSRF, json={"detect_objects": ["ufo"]})
    assert bad.status_code == 422
