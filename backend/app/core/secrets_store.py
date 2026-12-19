"""Rahasia yang dibuat otomatis saat SECRET_KEY/CREDENTIAL_KEY tidak diisi.

Disimpan di DATA_DIR/secrets.json (izin 600) dan ikut backup konfigurasi,
sehingga password kamera tetap bisa didekripsi setelah restore. Rahasia yang
sudah ada TIDAK PERNAH ditimpa.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import tempfile
from pathlib import Path

from app.core.config import Settings

log = logging.getLogger(__name__)
FILE_NAME = "secrets.json"
ADMIN_PASSWORD_FILE = "ADMIN-PASSWORD-AWAL.txt"


def _write_private(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def ensure_secrets(settings: Settings) -> Settings:
    if settings.secret_key and settings.credential_key:
        return settings
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    path = settings.data_dir / FILE_NAME
    stored: dict[str, str] = {}
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
    changed = False
    if not stored.get("secret_key"):
        stored["secret_key"] = secrets.token_urlsafe(48)
        changed = True
    if not stored.get("credential_key"):
        stored["credential_key"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
        changed = True
    if changed:
        _write_private(path, json.dumps(stored, indent=2))
        log.warning("Kunci rahasia dibuat otomatis di %s. Ikut backup konfigurasi; jangan dihapus.", path)
    updates = {}
    if not settings.secret_key:
        updates["secret_key"] = stored["secret_key"]
    if not settings.credential_key:
        updates["credential_key"] = stored["credential_key"]
    # Validasi ulang nilai dari file.
    return Settings.model_validate({**settings.model_dump(), **updates})


def generate_admin_password(settings: Settings) -> str:
    """Password admin awal acak; ditulis ke file (600) agar bisa dibaca dari CasaOS Files."""
    password = secrets.token_urlsafe(12)
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    _write_private(settings.data_dir / ADMIN_PASSWORD_FILE,
                   "Password admin awal HOME CCTV CENTER (wajib diganti saat login pertama):\n"
                   f"username: {settings.admin_username}\npassword: {password}\n"
                   "File ini terhapus otomatis setelah password diganti.\n")
    return password


def remove_admin_password_file(settings: Settings) -> None:
    (settings.data_dir / ADMIN_PASSWORD_FILE).unlink(missing_ok=True)
