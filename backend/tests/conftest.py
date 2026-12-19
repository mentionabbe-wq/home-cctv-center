from __future__ import annotations

import base64
import os
from pathlib import Path

import pytest

from app.core.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = REPO_ROOT / "database" / "migrations"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    recordings = tmp_path / "recordings"
    data.mkdir()
    recordings.mkdir()
    return Settings(
        secret_key="t" * 48,
        credential_key=base64.urlsafe_b64encode(os.urandom(32)).decode(),
        data_dir=data,
        migrations_dir=MIGRATIONS,
        recordings_path=recordings,
        backup_dir=tmp_path / "backups",
        frigate_config_path=tmp_path / "frigate" / "config.yml",
        # Port 9 (discard) di localhost: koneksi langsung ditolak -> Frigate "offline".
        frigate_url="http://127.0.0.1:9",
    )
