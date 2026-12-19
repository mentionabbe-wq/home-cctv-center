from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.frigate_stats import summarize
from tests.conftest import CSRF, FakeFrigate


def _active_camera(admin: TestClient) -> dict:
    cam = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Ruang Tamu", "brand": "tplink", "host": "192.168.1.60",
        "username": "u", "password": "p"}).json()
    admin.post(f"/api/cameras/{cam['id']}/test", headers=CSRF)
    admin.post(f"/api/cameras/{cam['id']}/activate", headers=CSRF)
    return cam


def test_snapshot_proxy_only_for_active(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    draft = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Draft", "host": "192.168.1.61"}).json()
    assert admin.get(f"/api/cameras/{draft['id']}/snapshot").status_code == 409

    cam = _active_camera(admin)
    r = admin.get(f"/api/cameras/{cam['id']}/snapshot?h=240")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert fake_frigate.last_snapshot == ("ruang_tamu", 240)
    assert admin.get(f"/api/cameras/{cam['id']}/snapshot?h=5000").status_code == 422


def test_activity_feed(admin: TestClient) -> None:
    _active_camera(admin)
    items = admin.get("/api/system/activity").json()
    actions = [i["action"] for i in items]
    assert actions[:2] == ["camera.activate", "camera.create"]
    assert items[0]["camera_name"] == "Ruang Tamu"
    assert all(not i["action"].startswith("auth.") for i in items)


def test_frigate_summary_endpoint(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    _active_camera(admin)
    fake_frigate.stats_data = {
        "cameras": {"ruang_tamu": {"camera_fps": 15.1, "process_fps": 5.0, "detection_fps": 0.0}},
        "detectors": {"ov": {"inference_speed": 12.34}},
        "service": {"version": "0.18.4", "uptime": 3600},
        "cpu_usages": {"frigate.full_system": {"cpu": "21.5"}},
    }
    s = admin.get("/api/system/frigate").json()
    assert s["reachable"] is True and s["version"] == "0.18.4"
    assert s["cameras"][0] == {"slug": "ruang_tamu", "name": "Ruang Tamu", "camera_fps": 15.1,
                               "process_fps": 5.0, "detection_fps": 0.0, "skipped_fps": None,
                               "detection_enabled": None}
    assert s["detectors"] == [{"name": "ov", "inference_speed_ms": 12.34}]
    assert s["system_cpu_percent"] == 21.5


def test_summarize_tolerates_missing_fields() -> None:
    s = summarize({}, {"a": "A"})
    assert s["cameras"][0]["camera_fps"] is None and s["detectors"] == [] and s["version"] is None
