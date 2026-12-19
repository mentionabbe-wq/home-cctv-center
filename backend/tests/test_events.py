from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.events import motion_periods, normalize_event
from tests.conftest import CSRF, FakeFrigate

EV = {"id": "1797642000.123456-abc123", "camera": "teras", "label": "person", "start_time": 1797642000.1,
      "end_time": 1797642012.5, "has_snapshot": True, "has_clip": True, "zones": ["pintu"],
      "data": {"top_score": 0.8712}}


def _active(admin: TestClient) -> dict:
    cam = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Teras", "brand": "tplink", "host": "192.168.1.70", "username": "u", "password": "p"}).json()
    admin.post(f"/api/cameras/{cam['id']}/test", headers=CSRF)
    admin.post(f"/api/cameras/{cam['id']}/activate", headers=CSRF)
    return cam


def test_list_events_filters_and_normalizes(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cam = _active(admin)
    fake_frigate.events_data = [
        EV,
        {**EV, "id": "1797642100.5-zzzz", "label": "car", "start_time": 1797642100.5, "data": {}, "top_score": 0.6},
        {**EV, "id": "1797642200.5-xxxx", "camera": "kamera_asing"},  # bukan kamera aplikasi
        {**EV, "id": "../../etc"},  # id tidak valid
    ]
    r = admin.get(f"/api/events?camera_id={cam['id']}&category=person&limit=10")
    assert r.status_code == 200
    assert fake_frigate.events_params["cameras"] == "teras"
    assert fake_frigate.events_params["labels"] == "person"
    items = r.json()
    assert [i["id"] for i in items] == ["1797642100.5-zzzz", EV["id"]]
    assert items[0]["category"] == "vehicle" and items[0]["score"] == 0.6
    assert items[1]["camera_name"] == "Teras" and items[1]["score"] == 0.871
    assert admin.get("/api/events?category=ufo").status_code == 422


def test_event_images_only_for_own_cameras(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    _active(admin)
    foreign = {**EV, "id": "1797642300.1-yyyy", "camera": "kamera_asing"}
    fake_frigate.events_data = [EV, foreign]
    r = admin.get(f"/api/events/{EV['id']}/thumbnail")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert admin.get(f"/api/events/{EV['id']}/snapshot?h=480").content.endswith(b"snapshot")
    assert admin.get(f"/api/events/{foreign['id']}/thumbnail").status_code == 404
    assert admin.get("/api/events/bad%20id/thumbnail").status_code == 404


def test_motion_periods_endpoint(admin: TestClient, fake_frigate: FakeFrigate) -> None:
    cam = _active(admin)
    fake_frigate.segments = [
        {"start_time": 100, "end_time": 110, "motion": 4, "objects": 0},
        {"start_time": 110, "end_time": 120, "motion": 2, "objects": 0},
        {"start_time": 120, "end_time": 130, "motion": 0, "objects": 0},
        {"start_time": 200, "end_time": 210, "motion": 1, "objects": 1},
    ]
    r = admin.get(f"/api/events/motion?camera_id={cam['id']}&after=50&before=500")
    assert r.status_code == 200
    assert [(p["start"], p["end"]) for p in r.json()] == [(200, 210), (100, 120)]


def test_viewer_needs_login(client: TestClient) -> None:
    assert client.get("/api/events").status_code == 401


def test_helpers() -> None:
    assert normalize_event({**EV, "start_time": None}, {"teras": "T"}) is None
    assert motion_periods([{"start": 0, "end": 10, "motion": 1, "objects": 0},
                           {"start": 35, "end": 45, "motion": 1, "objects": 0}]) == [
        {"start": 0, "end": 45, "motion": 2, "objects": 0}]
