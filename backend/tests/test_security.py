"""Pengujian keamanan menyeluruh (Fase 6).

Daftar endpoint diambil OTOMATIS dari aplikasi, jadi endpoint baru yang lupa
diproteksi langsung membuat test ini gagal.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import ADMIN_PASS, ADMIN_USER, CSRF, REPO_ROOT, login

# Endpoint yang memang boleh diakses tanpa login.
PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/health/ready"),
    ("POST", "/api/auth/login"),
    ("GET", "/api/auth/verify"),       # mengembalikan 401 sendiri tanpa sesi
    ("GET", "/api/auth/verify-vod"),   # idem
}
# Endpoint yang boleh dipakai semua peran (termasuk Penonton) untuk mengubah data miliknya.
SELF_SERVICE = {
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/change-password"),
    ("DELETE", "/api/auth/sessions/{session_id}"),
    ("POST", "/api/auth/sessions/revoke-others"),
}
ADMIN_ONLY_GET = {"/api/users", "/api/audit", "/api/system/backups", "/api/system/backups/{name}",
                  "/api/system/security"}

CAM_PASSWORD = "Kamera-Rahasia-#991"
TUYA_SECRET = "tuyaClientSecret12345"
VIEWER_PASS = "Penonton-Rumah-42"


def _walk(routes) -> list[APIRoute]:
    """Kumpulkan APIRoute, termasuk di dalam router yang di-include (FastAPI baru membungkusnya)."""
    found: list[APIRoute] = []
    for r in routes:
        if isinstance(r, APIRoute):
            found.append(r)
        elif getattr(r, "original_router", None) is not None:
            found += _walk(r.original_router.routes)
        elif getattr(r, "routes", None):
            found += _walk(r.routes)
    return found


def _routes(client: TestClient) -> list[tuple[str, str]]:
    out = set()
    for r in _walk(client.app.routes):
        for m in r.methods:
            if m != "HEAD":
                out.add((m, r.path))
    return sorted(out)


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _viewer(admin: TestClient) -> TestClient:
    r = admin.post("/api/users", headers=CSRF, json={"username": "ibu", "password": VIEWER_PASS, "role": "viewer"})
    assert r.status_code == 201, r.text
    admin.post("/api/auth/logout", headers=CSRF)
    assert login(admin, "ibu", VIEWER_PASS).status_code == 200
    assert admin.post("/api/auth/change-password", headers=CSRF,
                      json={"current_password": VIEWER_PASS, "new_password": "Penonton-Baru-77"}).status_code == 204
    return admin


def test_route_inventory_is_known(client: TestClient) -> None:
    routes = _routes(client)
    assert len(routes) > 30
    paths = {p for _, p in routes}
    assert PUBLIC <= set(routes)
    assert ADMIN_ONLY_GET <= paths


def test_every_non_public_route_requires_login(client: TestClient) -> None:
    for method, path in _routes(client):
        if (method, path) in PUBLIC:
            continue
        r = client.request(method, _concrete(path), headers=CSRF, json={})
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"


def test_every_mutation_requires_csrf_header(admin: TestClient) -> None:
    for method, path in _routes(admin):
        if method == "GET":
            continue
        r = admin.request(method, _concrete(path), json={})
        assert r.status_code == 403, f"{method} {path} -> {r.status_code}"
        assert "CSRF" in r.text or "X-Requested-With" in r.text or "header" in r.text.lower(), path


def test_viewer_cannot_mutate_or_read_admin_data(admin: TestClient) -> None:
    viewer = _viewer(admin)
    for method, path in _routes(viewer):
        if (method, path) in PUBLIC | SELF_SERVICE:
            continue
        if method == "GET" and path not in ADMIN_ONLY_GET:
            continue
        r = viewer.request(method, _concrete(path), headers=CSRF, json={})
        assert r.status_code == 403, f"viewer {method} {path} -> {r.status_code}"


def test_must_change_password_blocks_everything_else(client: TestClient) -> None:
    assert login(client, ADMIN_USER, ADMIN_PASS).status_code == 200
    assert client.get("/api/cameras").status_code == 403
    assert client.get("/api/events").status_code == 403
    assert client.get("/api/auth/verify", headers={"X-Original-URI": "/live/mse/api/ws?src=x"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 200


def test_camera_secrets_never_reach_the_browser(admin: TestClient, settings: Settings) -> None:
    r = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Teras", "brand": "tplink", "host": "192.168.1.70", "username": "admin",
        "password": CAM_PASSWORD, "main_path": "/stream1"})
    assert r.status_code == 201
    r = admin.post("/api/cameras", headers=CSRF, json={
        "name": "Bardi", "brand": "bardi", "host": "192.168.1.71", "source_type": "tuya",
        "tuya": {"mode": "cloud", "host": "openapi.tuyaus.com", "device_id": "abcd1234", "uid": "u1",
                 "client_id": "c1", "client_secret": TUYA_SECRET}})
    assert r.status_code == 201, r.text
    admin.post("/api/cameras/1/test", headers=CSRF)
    admin.post("/api/cameras/1/activate", headers=CSRF)

    seen = []
    for method, path in _routes(admin):
        if method != "GET" or (method, path) in PUBLIC or "{name}" in path:
            continue
        resp = admin.get(_concrete(path))
        seen.append(path)
        body = resp.text
        assert CAM_PASSWORD not in body, path
        assert TUYA_SECRET not in body, path
        assert not re.search(r"rtsp://[^/\s\"]*:[^@\s\"]*@", body), path
    assert "/api/cameras/{camera_id}" in seen

    # Di database pun tidak tersimpan plaintext.
    raw = settings.database_path.read_bytes()
    assert CAM_PASSWORD.encode() not in raw and TUYA_SECRET.encode() not in raw


def test_session_cookie_flags(settings: Settings, fake_frigate, fake_prober) -> None:
    for secure in (False, True):
        s = settings.model_copy(update={"cookie_secure": secure})
        app = create_app(s, frigate=fake_frigate, prober_factory=lambda st: fake_prober, background=False)
        with TestClient(app) as c:
            r = login(c, ADMIN_USER, ADMIN_PASS)
            cookie = r.headers["set-cookie"]
            assert "HttpOnly" in cookie and "SameSite=strict" in cookie.replace("Strict", "strict")
            assert "Path=/" in cookie
            assert ("Secure" in cookie) is secure


def test_session_listing_and_revocation(admin: TestClient, client: TestClient, settings: Settings,
                                        fake_frigate, fake_prober) -> None:
    # Perangkat kedua login dengan akun yang sama.
    app2 = create_app(settings, frigate=fake_frigate, prober_factory=lambda st: fake_prober, background=False)
    with TestClient(app2) as phone:
        assert login(phone, ADMIN_USER, "Kuat-Sekali-9876").status_code == 200
        sessions = admin.get("/api/auth/sessions").json()
        assert len(sessions) == 2 and sum(s["current"] for s in sessions) == 1
        assert all(len(s["id"]) == 16 for s in sessions)
        current = next(s for s in sessions if s["current"])
        other = next(s for s in sessions if not s["current"])

        assert admin.delete(f"/api/auth/sessions/{current['id']}", headers=CSRF).status_code == 400
        assert admin.delete("/api/auth/sessions/zzz", headers=CSRF).status_code == 400
        assert admin.delete(f"/api/auth/sessions/{other['id']}", headers=CSRF).status_code == 204
        assert phone.get("/api/cameras").status_code == 401

        assert login(phone, ADMIN_USER, "Kuat-Sekali-9876").status_code == 200
        assert admin.post("/api/auth/sessions/revoke-others", headers=CSRF).status_code == 204
        assert phone.get("/api/cameras").status_code == 401
        assert admin.get("/api/cameras").status_code == 200
    actions = [a["action"] for a in admin.get("/api/audit?action=auth.session").json()["items"]]
    assert actions.count("auth.session_revoke") == 2


def test_relogin_revokes_previous_session_of_same_browser(admin: TestClient) -> None:
    old = admin.cookies.get("cctv_session")
    assert login(admin, ADMIN_USER, "Kuat-Sekali-9876").status_code == 200
    assert admin.cookies.get("cctv_session") != old
    assert len(admin.get("/api/auth/sessions").json()) == 1
    admin.cookies.set("cctv_session", old)
    assert admin.get("/api/cameras").status_code == 401


def test_security_check_panel(admin: TestClient) -> None:
    r = admin.get("/api/system/security", headers={"host": "nvr.tail1234.ts.net"})
    assert r.status_code == 200
    data = r.json()
    assert data["access_path"] == "tailscale_https"
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["cookie_secure"]["level"] == "warn"
    assert ids["default_password"]["level"] == "ok"
    assert ids["backup"]["level"] == "warn"
    assert admin.get("/api/system/security", headers={"host": "100.101.102.103:8080"}).json()["access_path"] == "tailscale"
    assert admin.get("/api/system/security", headers={"host": "192.168.1.10:8080"}).json()["access_path"] == "lan"


def test_injection_and_traversal_inputs_rejected(admin: TestClient) -> None:
    bad_hosts = ["192.168.1.5; rm -rf /", "rtsp://192.168.1.5", "frigate", "127.0.0.1", "169.254.1.1",
                 "../../etc/passwd", "192.168.1.5 192.168.1.6", "8.8.8.8"]
    for host in bad_hosts:
        r = admin.post("/api/cameras", headers=CSRF, json={"name": "X", "host": host})
        assert r.status_code == 422, host
    # ';' dan '&' sah di path RTSP (RFC 3986); proses dijalankan tanpa shell (lihat test di bawah).
    for path in ["stream1", "/a b", "/x?y=`id`", "/x|id", "/x\nrm", '/x"y', "/x<script>"]:
        r = admin.post("/api/cameras", headers=CSRF, json={"name": "X", "host": "192.168.1.5", "main_path": path})
        assert r.status_code == 422, path
    # Nama berisi karakter SQL disimpan apa adanya (query berparameter).
    name = "Teras'); DROP TABLE cameras;--"
    r = admin.post("/api/cameras", headers=CSRF, json={"name": name, "host": "192.168.1.9"})
    assert r.status_code == 201 and r.json()["name"] == name
    assert admin.get("/api/cameras").status_code == 200
    # Nama file backup & id event tidak bisa dipakai untuk traversal.
    assert admin.get("/api/system/backups/..%2F..%2Fcctv.db").status_code in (400, 404)
    assert admin.get("/api/events/..%2F..%2Fapi%2Fconfig/thumbnail").status_code == 404
    for uri in ["/vod/teras/start/1/end/2/../../api/config", "/vod/teras/start/1/end/99999/index.m3u8"]:
        assert admin.get("/api/auth/verify-vod", headers={"X-Original-URI": uri}).status_code == 403


def test_oversized_and_malformed_bodies(admin: TestClient) -> None:
    r = admin.post("/api/cameras", headers=CSRF, json={"name": "A" * 5000, "host": "192.168.1.5"})
    assert r.status_code == 422
    r = admin.post("/api/cameras", headers={**CSRF, "content-type": "application/json"}, content=b"{not json")
    assert r.status_code == 422
    r = admin.post("/api/auth/login", headers=CSRF, json={"username": "x" * 10000, "password": "y"})
    assert r.status_code in (401, 422)


def test_security_headers_present(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "server" not in {k.lower() for k in r.headers} or "uvicorn" not in r.headers.get("server", "")


# ------------- Pemeriksaan statis konfigurasi deploy -------------

def test_nginx_frigate_proxies_are_all_gated() -> None:
    raw = (REPO_ROOT / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    conf = "\n".join(line.split("#", 1)[0].rstrip() for line in raw.splitlines())
    blocks = re.findall(r"location\s+([^{]+)\{(.*?)\n    \}", conf, re.S)
    gated = 0
    for head, body in blocks:
        if "$frigate_upstream" in body:
            assert "auth_request" in body, head
            assert 'proxy_set_header Cookie ""' in body, head
            gated += 1
        if head.strip().startswith("= /_auth"):
            assert "internal;" in body, head
    assert gated == 2
    # Endpoint go2rtc/Frigate yang memuat kredensial tidak pernah di-proxy.
    assert "/api/go2rtc" not in conf and "location /api/config" not in conf
    for header in ("X-Frame-Options", "Content-Security-Policy", "X-Content-Type-Options"):
        assert header in conf
    assert "server_tokens off" in conf


def test_compose_exposes_only_safe_ports() -> None:
    compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert "ports" not in services["backend"]
    frigate_ports = services["frigate"].get("ports", [])
    assert frigate_ports == ["${FRIGATE_UI_BIND:-127.0.0.1}:${FRIGATE_UI_PORT:-8971}:8971"]
    for name, svc in services.items():
        assert not svc.get("privileged"), name
        assert svc.get("network_mode") != "host", name
        for p in svc.get("ports", []):
            assert not re.search(r"(^|:)(5000|1984|8554|554)(:|$)", str(p)), (name, p)
    for name in ("backend", "frontend"):
        assert services[name]["cap_drop"] == ["ALL"]
        assert "no-new-privileges:true" in services[name]["security_opt"]


def test_env_example_has_no_real_secrets() -> None:
    env = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    values = dict(line.split("=", 1) for line in env.splitlines() if "=" in line and not line.startswith("#"))
    for key in ("SECRET_KEY", "CREDENTIAL_KEY", "ADMIN_PASSWORD"):
        assert values.get(key, "").strip() in ("", "change-me", "GANTI"), key
    assert values.get("COOKIE_SECURE", "false").strip().lower() in ("false", "true")


def test_backend_never_uses_a_shell() -> None:
    for f in (REPO_ROOT / "backend" / "app").rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "shell=True" not in text and "create_subprocess_shell" not in text, f
        assert "os.system(" not in text and "os.popen(" not in text, f


def test_frontend_never_builds_rtsp_urls() -> None:
    src = Path(REPO_ROOT / "frontend" / "src")
    for f in src.rglob("*.ts*"):
        text = f.read_text(encoding="utf-8")
        assert "rtsp://" not in text, f
        assert "localStorage.setItem(\"token" not in text, f


def test_casaos_compose_is_safe_and_self_contained() -> None:
    compose = yaml.safe_load((REPO_ROOT / "casaos" / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert set(services) == {"init", "frigate", "backend", "frontend"}
    for name, svc in services.items():
        assert "build" not in svc and "env_file" not in svc, name
        assert not svc.get("privileged") and svc.get("network_mode") != "host", name
        for p in svc.get("ports", []):
            assert not re.search(r"(^|:)(5000|1984|8554|554)(:|$)", str(p)), (name, p)
    assert services["frigate"]["ports"] == ["127.0.0.1:8971:8971"]
    assert "ports" not in services["backend"]
    assert services["backend"]["image"].startswith("ghcr.io/")
    env = services["backend"]["environment"]
    assert "SECRET_KEY" not in env and "CREDENTIAL_KEY" not in env and "ADMIN_PASSWORD" not in env
    for name in ("backend", "frontend"):
        assert services[name]["cap_drop"] == ["ALL"]
    # Rekaman & data sama-sama di folder host yang konsisten antar service.
    rec = {v.split(":")[0] for s in services.values() for v in s.get("volumes", [])
           if isinstance(v, str) and v.split(":")[1] in ("/recordings", "/media/frigate")}
    assert len(rec) == 1
    assert compose["x-casaos"]["port_map"] == services["frontend"]["ports"][0].split(":")[0]
