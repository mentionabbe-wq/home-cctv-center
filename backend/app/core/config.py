"""Konfigurasi aplikasi dari environment (.env).

Gagal cepat (fail fast) bila rahasia wajib kosong atau lemah, supaya server
tidak pernah berjalan dengan kunci contoh/kosong.
"""

from __future__ import annotations

import base64
import binascii
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    # Rahasia
    secret_key: str = Field(min_length=32)
    credential_key: str

    # Akun admin pertama (dipakai Fase 2 saat DB kosong)
    admin_username: str = "admin"
    admin_password: str = ""

    # Sesi
    cookie_secure: bool = False
    session_ttl_minutes: int = Field(default=720, ge=5, le=60 * 24 * 30)

    # Lokasi
    data_dir: Path = Path("/data")
    migrations_dir: Path = Path("/app/database/migrations")
    frigate_url: str = "http://frigate:5000"
    frigate_config_path: Path = Path("/frigate-config/config.yml")
    # Restream RTSP go2rtc di dalam Frigate (hanya jaringan Docker internal).
    frigate_rtsp_url: str = "rtsp://frigate:8554"
    recordings_path: Path = Path("/recordings")
    backup_dir: Path = Path("/backups")

    # Rekaman & penyimpanan
    retention_days: int = Field(default=7, ge=1, le=365)
    storage_warn_percent: int = Field(default=85, ge=50, le=99)
    storage_critical_percent: int = Field(default=95, ge=50, le=99)
    backup_keep: int = Field(default=14, ge=1, le=365)

    log_level: str = "INFO"
    tz: str = "Asia/Jakarta"

    @field_validator("credential_key")
    @classmethod
    def _valid_fernet_key(cls, value: str) -> str:
        try:
            raw = base64.urlsafe_b64decode(value.encode())
        except (binascii.Error, ValueError) as exc:
            raise ValueError("CREDENTIAL_KEY bukan base64-url yang valid") from exc
        if len(raw) != 32:
            raise ValueError("CREDENTIAL_KEY harus 32 byte (base64-url, 44 karakter)")
        return value

    @field_validator("log_level")
    @classmethod
    def _valid_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("LOG_LEVEL harus DEBUG, INFO, WARNING, atau ERROR")
        return value

    @property
    def database_path(self) -> Path:
        return self.data_dir / "cctv.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
