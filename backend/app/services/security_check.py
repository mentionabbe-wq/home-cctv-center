"""Pemeriksaan keamanan yang bisa dilihat dari dalam aplikasi (panel admin).

Hal yang hanya terlihat dari host (port terbuka, izin file .env, Tailscale
Funnel) diperiksa oleh `scripts/security-check.sh`.
"""

from __future__ import annotations

import ipaddress
import sqlite3
from datetime import datetime, timedelta

from app.core.config import Settings
from app.core.timeutil import iso, utcnow
from app.services import backup as backup_service

TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")


def access_path(host: str | None, client_ip: str | None) -> str:
    """'tailscale_https' | 'tailscale' | 'lan' | 'unknown' untuk request saat ini."""
    name = (host or "").split(":")[0].lower()
    if name.endswith(".ts.net"):
        return "tailscale_https"
    for value in (name, client_ip or ""):
        try:
            if ipaddress.ip_address(value) in TAILSCALE_NET:
                return "tailscale"
        except ValueError:
            continue
    return "lan" if name else "unknown"


def _check(cid: str, level: str, title: str, detail: str) -> dict:
    return {"id": cid, "level": level, "title": title, "detail": detail}


def run(conn: sqlite3.Connection, settings: Settings, host: str | None, client_ip: str | None) -> dict:
    checks: list[dict] = []
    path = access_path(host, client_ip)

    if settings.cookie_secure:
        checks.append(_check("cookie_secure", "ok", "Cookie sesi hanya lewat HTTPS",
                             "COOKIE_SECURE=true: cookie tidak pernah dikirim lewat HTTP biasa."))
    elif path == "tailscale_https":
        checks.append(_check("cookie_secure", "warn", "HTTPS Tailscale aktif, tetapi cookie belum Secure",
                             "Set COOKIE_SECURE=true di .env lalu `docker compose up -d`. "
                             "Akses lewat http:// (LAN) setelah itu tidak bisa login."))
    else:
        checks.append(_check("cookie_secure", "info", "Cookie sesi tanpa flag Secure",
                             "Wajar untuk akses LAN/HTTP. Untuk akses jarak jauh aktifkan HTTPS dengan "
                             "`tailscale serve`, lalu COOKIE_SECURE=true (lihat docs/REMOTE-ACCESS.md)."))

    pending = [r["username"] for r in conn.execute(
        "SELECT username FROM users WHERE is_active = 1 AND must_change_password = 1")]
    checks.append(_check("default_password", "warn" if pending else "ok",
                         "Password awal belum diganti" if pending else "Semua password awal sudah diganti",
                         ", ".join(pending) if pending else "Tidak ada akun yang masih memakai password awal."))

    admins = conn.execute("SELECT count(*) FROM users WHERE is_active = 1 AND role = 'admin'").fetchone()[0]
    checks.append(_check("admins", "warn" if admins > 2 else "ok", f"{admins} akun admin aktif",
                         "Batasi admin seperlunya; anggota keluarga cukup peran Penonton."
                         if admins > 2 else "Jumlah admin wajar."))

    since = iso(utcnow() - timedelta(hours=24))
    failed = conn.execute("SELECT count(*) FROM audit_log WHERE action = 'auth.login' AND success = 0 AND ts >= ?",
                          (since,)).fetchone()[0]
    locked = [r["username"] for r in conn.execute(
        "SELECT username FROM users WHERE locked_until IS NOT NULL AND locked_until > ?", (iso(utcnow()),))]
    level = "warn" if failed >= 10 or locked else "ok"
    detail = f"{failed} login gagal dalam 24 jam."
    if locked:
        detail += " Terkunci sementara: " + ", ".join(locked) + "."
    checks.append(_check("failed_logins", level, "Percobaan login", detail))

    backups = backup_service.list_backups(settings)
    if not backups:
        checks.append(_check("backup", "warn", "Belum ada backup konfigurasi",
                             "Buat backup di Settings → Backup, simpan salinannya di luar server."))
    else:
        age = datetime.now() - datetime.fromisoformat(backups[0]["created_at"])
        days = age.days
        checks.append(_check("backup", "warn" if days > 7 else "ok",
                             f"Backup terakhir {days} hari lalu" if days else "Backup terakhir hari ini",
                             backups[0]["name"]))

    cams = conn.execute("SELECT count(*) FROM cameras WHERE username_enc IS NOT NULL OR password_enc IS NOT NULL"
                        " OR extra_enc IS NOT NULL").fetchone()[0]
    checks.append(_check("credentials", "ok", "Kredensial kamera terenkripsi",
                         f"{cams} kamera menyimpan kredensial, semuanya terenkripsi (Fernet) dan tidak "
                         "pernah dikirim ke browser."))

    return {"access_path": path, "checks": checks}
