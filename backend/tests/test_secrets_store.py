"""Instalasi tanpa .env (CasaOS): rahasia & password admin dibuat otomatis."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.secrets_store import ADMIN_PASSWORD_FILE, ensure_secrets
from app.main import create_app
from tests.conftest import CSRF, MIGRATIONS


def _bare(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", migrations_dir=MIGRATIONS,
                    recordings_path=tmp_path, backup_dir=tmp_path / "bk",
                    frigate_config_path=tmp_path / "frigate.yml")


def test_secrets_generated_once_and_reused(tmp_path: Path) -> None:
    s1 = ensure_secrets(_bare(tmp_path))
    assert len(s1.secret_key) >= 32 and len(s1.credential_key) == 44
    f = tmp_path / "data" / "secrets.json"
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    s2 = ensure_secrets(_bare(tmp_path))
    assert (s2.secret_key, s2.credential_key) == (s1.secret_key, s1.credential_key)
    assert json.loads(f.read_text())["credential_key"] == s1.credential_key


def test_env_values_win_and_file_untouched(tmp_path: Path) -> None:
    ensure_secrets(_bare(tmp_path))
    before = (tmp_path / "data" / "secrets.json").read_text()
    env = _bare(tmp_path).model_copy(update={"secret_key": "e" * 40})
    s = ensure_secrets(env)
    assert s.secret_key == "e" * 40
    assert (tmp_path / "data" / "secrets.json").read_text() == before


def test_first_start_creates_admin_password_file_then_removed(tmp_path: Path) -> None:
    settings = _bare(tmp_path)
    with TestClient(create_app(settings, background=False)) as c:
        pw_file = tmp_path / "data" / ADMIN_PASSWORD_FILE
        text = pw_file.read_text(encoding="utf-8")
        password = text.split("password: ")[1].splitlines()[0]
        assert c.post("/api/auth/login", headers=CSRF,
                      json={"username": "admin", "password": password}).status_code == 200
        r = c.post("/api/auth/change-password", headers=CSRF,
                   json={"current_password": password, "new_password": "Baru-Aman-12345"})
        assert r.status_code == 204
        assert not pw_file.exists()
    # Restart: tidak membuat password baru karena admin sudah ada.
    with TestClient(create_app(_bare(tmp_path), background=False)):
        assert not (tmp_path / "data" / ADMIN_PASSWORD_FILE).exists()
