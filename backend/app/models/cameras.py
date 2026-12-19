"""Skema kamera. Kredensial hanya MASUK (write-only); respons tidak pernah memuatnya."""

from __future__ import annotations

import ipaddress
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Brand = Literal["tplink", "bardi", "other"]
SourceType = Literal["rtsp", "onvif", "tapo", "tuya"]
CameraStatus = Literal["draft", "tested", "active", "disabled"]
DetectCategory = Literal["person", "vehicle", "animal"]

# Kategori -> label model COCO (SSDLite/YOLO bawaan Frigate).
DETECT_LABELS: dict[str, list[str]] = {
    "person": ["person"],
    "vehicle": ["car", "motorcycle", "bicycle", "bus", "truck"],
    "animal": ["cat", "dog", "bird"],
}

SLUG_PATTERN = r"^[a-z0-9][a-z0-9_]{1,39}$"
_PATH_RE = re.compile(r"^/[A-Za-z0-9._~!$&'()*+,;=:@%/?\-]{0,200}$")
_TUYA_HOST_RE = re.compile(r"^[a-z0-9.-]{3,100}\.[a-z]{2,}$")


def validate_camera_host(value: str) -> str:
    """Hanya alamat IP LAN literal.

    Menolak hostname (bisa mengarah ke layanan internal Docker seperti
    `frigate` atau `backend`) dan alamat loopback/link-local, sehingga fitur uji
    koneksi tidak bisa dipakai untuk memindai server sendiri atau internet.
    """
    value = value.strip()
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        raise ValueError("Isi alamat IP kamera (mis. 192.168.1.50), bukan nama host") from None
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        raise ValueError("Alamat IP ini tidak bisa dipakai untuk kamera")
    if not ip.is_private:
        raise ValueError("Kamera harus berada di jaringan lokal (IP privat)")
    return str(ip)


def validate_path(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not _PATH_RE.match(value):
        raise ValueError("Path stream harus diawali '/' tanpa spasi, mis. /stream1")
    return value


class TuyaParams(BaseModel):
    """Parameter sumber go2rtc `tuya://` (cloud Tuya — lihat docs/CAMERAS.md)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["cloud", "smart"] = "cloud"
    host: str = Field(description="mis. openapi.tuyaus.com atau protect-us.ismartlife.me")
    device_id: str = Field(min_length=4, max_length=64, pattern=r"^[A-Za-z0-9]+$")
    uid: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9]+$")
    client_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9]+$")
    client_secret: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=128)
    password: str | None = Field(default=None, max_length=128)

    @field_validator("host")
    @classmethod
    def _host(cls, v: str) -> str:
        v = v.strip().lower()
        if not _TUYA_HOST_RE.match(v):
            raise ValueError("Host Tuya tidak valid")
        return v

    @model_validator(mode="after")
    def _complete(self) -> "TuyaParams":
        if self.mode == "cloud" and not (self.uid and self.client_id and self.client_secret):
            raise ValueError("Mode cloud memerlukan uid, client_id dan client_secret")
        if self.mode == "smart" and not (self.email and self.password):
            raise ValueError("Mode smart memerlukan email dan password akun Smart Life")
        return self


class _CameraFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    brand: Brand | None = None
    model: str | None = Field(default=None, max_length=80)
    host: str | None = None
    source_type: SourceType | None = None
    rtsp_port: int | None = Field(default=None, ge=1, le=65535)
    onvif_port: int | None = Field(default=None, ge=1, le=65535)
    main_path: str | None = None
    sub_path: str | None = None
    username: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, max_length=128)
    tuya: TuyaParams | None = None
    record_enabled: bool | None = None
    detect_enabled: bool | None = None
    detect_objects: list[DetectCategory] | None = Field(default=None, min_length=1, max_length=3)

    _host = field_validator("host")(lambda cls, v: v if v is None else validate_camera_host(v))
    _main = field_validator("main_path")(lambda cls, v: validate_path(v))
    _sub = field_validator("sub_path")(lambda cls, v: validate_path(v))

    @field_validator("name", "model")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = " ".join(v.split())
        if not v:
            raise ValueError("Tidak boleh kosong")
        return v


class CameraCreate(_CameraFields):
    name: str = Field(min_length=1, max_length=80)
    host: str
    brand: Brand = "other"
    source_type: SourceType = "rtsp"
    rtsp_port: int = Field(default=554, ge=1, le=65535)
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)

    @model_validator(mode="after")
    def _by_source(self) -> "CameraCreate":
        if self.source_type == "tuya" and self.tuya is None:
            raise ValueError("Sumber tuya memerlukan parameter tuya")
        if self.source_type == "tapo" and not self.password:
            raise ValueError("Sumber tapo memerlukan password akun Tapo/TP-Link")
        if self.slug and self.slug.endswith("_sub"):
            raise ValueError("Slug tidak boleh diakhiri '_sub'")
        return self


class CameraUpdate(_CameraFields):
    clear_credentials: bool = False


class CameraHealth(BaseModel):
    online: bool | None = None
    last_online_at: str | None = None
    last_change_at: str | None = None
    fps: float | None = None
    detail: str | None = None


class CameraStreams(BaseModel):
    """Nama stream go2rtc — satu-satunya pengenal stream yang dikirim ke frontend."""

    main: str
    sub: str | None


class CameraOut(BaseModel):
    id: int
    slug: str
    name: str
    brand: Brand
    model: str | None
    host: str
    source_type: SourceType
    rtsp_port: int
    onvif_port: int | None
    main_path: str | None
    sub_path: str | None
    has_credentials: bool
    status: CameraStatus
    record_enabled: bool
    detect_enabled: bool
    detect_objects: list[DetectCategory]
    main_resolution: str | None
    sub_resolution: str | None
    main_codec: str | None
    sub_codec: str | None
    last_test_at: str | None
    last_test_result: dict[str, Any] | None
    streams: CameraStreams
    health: CameraHealth
    created_at: str
    updated_at: str


class ApplyResult(BaseModel):
    applied: bool
    method: str
    message: str


class CameraActionResult(BaseModel):
    camera: CameraOut
    frigate: ApplyResult | None = None
