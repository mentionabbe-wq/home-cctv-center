from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.services.recordings import days_from_summary, normalize_segments, storage_summary
from tests.conftest import CSRF, FakeFrigate

GB = 1024 ** 3


def _active(admin: TestClient, name: str = "Teras", host: str = "192.168.1.70") -> dict:
    cam = admin.post("/api/cameras", headers=CSRF, json={
        "name": name, "brand": "tplink", "host": host, "username": "u", "password": "p"}).json()
    admin.post(f"/api/cameras/{cam['id']}/test", headers=CSRF)
    admin.post(f"/api/cameras/{cam['id']}/activate", headers=CSRF)
    return cam


def test_segments_window_and_normalization(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cam = _active(admin)
    fake_frigate.segments = [
        {"start_time": 1000.0, "end_time": 1010.0, "motion": 5, "objects": 0},
        {"start_time": 990.0, "end_time": 1000.0, "motion": None, "objects": 1},
        {"start_time": "x", "end_time": 1},
    ]
    r = admin.get(f"/api/recordings/{cam['id']}/segments?after=900&before=2000")
    assert r.status_code == 200
    assert [s["start"] for s in r.json()] == [990.0, 1000.0]
    assert admin.get(f"/api/recordings/{cam['id']}/segments?after=1&before=200000").status_code == 422
    assert admin.get(f"/api/recordings/{cam['id']}/segments?after=10&before=5").status_code == 422


def test_draft_camera_has_no_recordings(admin: TestClient) -> None:
    draft = admin.post("/api/cameras", headers=CSRF, json={"name": "D", "host": "192.168.1.71"}).json()
    assert admin.get(f"/api/recordings/{draft['id']}/days").status_code == 409


def test_status_marks_recording(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cam = _active(admin)
    now = time.time()
    fake_frigate.segments = [{"start_time": now - 70, "end_time": now - 60}]
    fake_frigate.summary = [{"day": "2026-12-18", "hours": []}, {"day": "2026-12-19", "hours": []}]
    data = admin.get("/api/recordings/status").json()
    item = data["cameras"][0]
    assert item["camera_id"] == cam["id"] and item["recording"] is True
    assert item["days"] == 2 and item["oldest_day"] == "2026-12-18"


def test_clip_download_limits_and_audit(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cam = _active(admin)
    assert admin.get(f"/api/recordings/{cam['id']}/clip?start=1000&end=4000").status_code == 422
    r = admin.get(f"/api/recordings/{cam['id']}/clip?start=1000&end=1060")
    assert r.status_code == 200 and r.content == b"mp4-data"
    assert "attachment" in r.headers["content-disposition"]
    assert fake_frigate.clip_calls == [("teras", 1000.0, 1060.0)]
    actions = [a["action"] for a in admin.get("/api/audit?action=recording.").json()["items"]]
    assert actions == ["recording.download"]
    fake_frigate.clip_status = 404
    assert admin.get(f"/api/recordings/{cam['id']}/clip?start=1000&end=1060").status_code == 404


def test_verify_vod(admin: TestClient, client: TestClient) -> None:
    _active(admin)
    def v(c: TestClient, uri: str) -> int:
        return c.get("/api/auth/verify-vod", headers={"X-Original-URI": uri}).status_code
    ok = "/vod/teras/start/1000/end/2000/index.m3u8"
    assert v(admin, ok) == 204
    assert v(admin, "/vod/teras/start/1000/end/2000/seg-1-v1.m4s") == 204
    assert v(admin, "/vod/lain/start/1000/end/2000/index.m3u8") == 403
    assert v(admin, "/vod/teras/start/1000/end/99999/index.m3u8") == 403
    assert v(admin, "/vod/teras/start/1000/end/2000/../../api/config") == 403
    assert v(admin, "/api/config/raw") == 403
    client.cookies.clear()
    assert v(client, ok) == 401


def test_storage_endpoint(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    _active(admin)
    fake_frigate.storage = {"teras": {"usage": 2048, "bandwidth": 100, "usage_percent": 50}}
    s = admin.get("/api/storage").json()
    assert s["frigate_reachable"] is True
    assert s["cameras"][0]["usage_bytes"] == 2 * GB
    assert s["daily_bytes"] == 100 * 24 * 1024 * 1024
    assert s["retention_days"] == 7


def test_storage_summary_estimates() -> None:
    disk = {"available": True, "free_bytes": 100 * GB}
    s = storage_summary(disk, {"a": {"usage": 10 * 1024, "bandwidth": 1024 / 24 * 10}}, {"a": "A"}, 7)
    # 10 GB/hari; 7 hari = 70 GB <= 100 + 10 GB
    assert round(s["daily_bytes"] / GB, 3) == 10
    assert s["retention_fits"] is True
    assert round(s["days_until_full"], 1) == 10.0
    assert round(s["max_retention_days"], 1) == 11.0
    s2 = storage_summary(disk, None, {"a": "A"}, 7)
    assert s2["daily_bytes"] is None and s2["retention_fits"] is None and s2["recordings_bytes"] is None


def test_days_from_summary_shapes() -> None:
    assert days_from_summary([{"day": "2026-12-19"}, {"day": "2026-12-18"}], "UTC") == ["2026-12-18", "2026-12-19"]
    assert days_from_summary({"2026-12-17": True, "2026-12-16": False}, "UTC") == ["2026-12-17"]
    assert days_from_summary([{"hour": "2026-12-15 10"}], "UTC") == ["2026-12-15"]
    assert days_from_summary("bogus", "UTC") == []
    assert normalize_segments([{"start_time": 5, "end_time": 5}]) == []
