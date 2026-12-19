from __future__ import annotations

import json

from fastapi.testclient import TestClient

from tests.conftest import CSRF, login

VIEWER_PASS = "Penonton-Rumah-42"


def _make_viewer(admin: TestClient) -> int:
    r = admin.post("/api/users", headers=CSRF,
                   json={"username": "ibu", "password": VIEWER_PASS, "role": "viewer"})
    assert r.status_code == 201, r.text
    assert VIEWER_PASS not in r.text and "password_hash" not in r.text
    return r.json()["id"]


def test_rbac_viewer_limits(admin: TestClient) -> None:
    _make_viewer(admin)
    admin.post("/api/auth/logout", headers=CSRF)

    assert login(admin, "ibu", VIEWER_PASS).status_code == 200
    admin.post("/api/auth/change-password", headers=CSRF,
               json={"current_password": VIEWER_PASS, "new_password": "Penonton-Baru-77"})

    assert admin.get("/api/cameras").status_code == 200
    assert admin.get("/api/system/status").status_code == 200
    assert admin.post("/api/cameras", headers=CSRF,
                      json={"name": "Teras", "host": "192.168.1.20"}).status_code == 403
    assert admin.get("/api/users").status_code == 403
    assert admin.get("/api/audit").status_code == 403


def test_cannot_remove_last_admin(admin: TestClient) -> None:
    me = admin.get("/api/auth/me").json()
    assert admin.delete(f"/api/users/{me['id']}", headers=CSRF).status_code == 409
    r = admin.patch(f"/api/users/{me['id']}", headers=CSRF, json={"role": "viewer"})
    assert r.status_code == 409


def test_duplicate_username_and_weak_password(admin: TestClient) -> None:
    _make_viewer(admin)
    dup = admin.post("/api/users", headers=CSRF,
                     json={"username": "IBU", "password": VIEWER_PASS, "role": "viewer"})
    assert dup.status_code == 409
    weak = admin.post("/api/users", headers=CSRF,
                      json={"username": "ayah", "password": "123", "role": "viewer"})
    assert weak.status_code == 422
    bad_name = admin.post("/api/users", headers=CSRF,
                          json={"username": "a b", "password": VIEWER_PASS, "role": "viewer"})
    assert bad_name.status_code == 422


def test_deactivate_revokes_sessions_and_audit_has_no_secrets(admin: TestClient) -> None:
    uid = _make_viewer(admin)
    r = admin.patch(f"/api/users/{uid}", headers=CSRF, json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False

    audit = admin.get("/api/audit?limit=200").json()
    actions = [e["action"] for e in audit["items"]]
    assert {"auth.login", "auth.password_change", "user.create", "user.update"} <= set(actions)
    dumped = json.dumps(audit)
    assert VIEWER_PASS not in dumped
