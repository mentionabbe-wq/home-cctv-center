from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import ADMIN_PASS, ADMIN_USER, CSRF, NEW_ADMIN_PASS, login


def test_login_requires_csrf_header(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"username": ADMIN_USER, "password": ADMIN_PASS})
    assert r.status_code == 403


def test_bootstrap_admin_must_change_password(client: TestClient) -> None:
    r = login(client, ADMIN_USER, ADMIN_PASS)
    assert r.status_code == 200
    assert r.json() == {"id": 1, "username": "admin", "role": "admin", "must_change_password": True}

    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/" in cookie

    # Selama wajib ganti password, API lain ditolak.
    assert client.get("/api/cameras").status_code == 403
    assert client.get("/api/auth/me").status_code == 200

    weak = client.post("/api/auth/change-password", headers=CSRF,
                       json={"current_password": ADMIN_PASS, "new_password": "pendek"})
    assert weak.status_code == 422

    ok = client.post("/api/auth/change-password", headers=CSRF,
                     json={"current_password": ADMIN_PASS, "new_password": NEW_ADMIN_PASS})
    assert ok.status_code == 204
    assert client.get("/api/cameras").status_code == 200
    assert client.get("/api/auth/me").json()["must_change_password"] is False


def test_wrong_password_and_lockout(client: TestClient) -> None:
    for _ in range(4):
        assert login(client, ADMIN_USER, "salah-salah-salah").status_code == 401
    r = login(client, ADMIN_USER, "salah-salah-salah")
    assert r.status_code == 423
    # Password benar pun ditolak selama terkunci.
    assert login(client, ADMIN_USER, ADMIN_PASS).status_code == 423


def test_unknown_user_same_message(client: TestClient) -> None:
    a = login(client, "tidak-ada", "apapun-apapun")
    b = login(client, ADMIN_USER, "apapun-apapun")
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


def test_logout_revokes_session(admin: TestClient) -> None:
    assert admin.get("/api/cameras").status_code == 200
    assert admin.post("/api/auth/logout", headers=CSRF).status_code == 204
    assert admin.get("/api/cameras").status_code == 401


def test_mutation_without_csrf_header_rejected(admin: TestClient) -> None:
    r = admin.post("/api/cameras", json={"name": "Teras", "host": "192.168.1.20"})
    assert r.status_code == 403


def test_only_token_hash_is_stored(admin: TestClient, settings: Settings) -> None:
    token = admin.cookies.get("cctv_session")
    assert token
    conn = sqlite3.connect(settings.database_path)
    try:
        hashes = [r[0] for r in conn.execute("SELECT token_hash FROM sessions")]
        pw = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    finally:
        conn.close()
    assert token not in hashes and all(len(h) == 64 for h in hashes)
    assert pw.startswith("$argon2id$")


def test_unauthenticated_requests_rejected(client: TestClient) -> None:
    for path in ("/api/cameras", "/api/users", "/api/audit", "/api/system/status"):
        assert client.get(path).status_code == 401, path
