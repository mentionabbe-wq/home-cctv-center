"""Pembangkit config Frigate dari database kamera.

- Bagian yang DIKELOLA backend: `go2rtc.streams`, `cameras`, dan jumlah hari
  retensi di `record`. Bagian lain (detektor, model, auth, dll.) dibiarkan
  seperti di file — pengguna boleh menyesuaikannya.
- Setiap kamera aktif menjadi dua stream go2rtc: `<slug>` (main, rekaman) dan
  `<slug>_sub` (live view & deteksi). Frigate mengambil keduanya dari restream
  lokal go2rtc (rtsp://127.0.0.1:8554/...), sehingga kamera hanya melayani
  satu koneksi per stream.
- Cara menerapkan:
    1. POST /api/config/save?save_option=restart — Frigate memvalidasi config
       dulu; bila ditolak, file lama tetap dipakai dan pesannya diteruskan.
    2. Bila Frigate tidak berjalan: file ditulis langsung (atomik, mode 600),
       Frigate memakainya saat start berikutnya.
  Salinan config sebelumnya disimpan sebagai config.yml.bak.
"""

from __future__ import annotations

import copy
import logging
import os
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import yaml

from app.core.crypto import CredentialCipher
from app.models.cameras import DETECT_LABELS
from app.services import cameras as camera_service

log = logging.getLogger(__name__)

PLACEHOLDER = "_placeholder"
HEADER = (
    "# =====================================================================\n"
    "# DIKELOLA OTOMATIS oleh HOME CCTV CENTER.\n"
    "# Bagian `go2rtc.streams`, `cameras`, dan hari retensi `record` ditulis\n"
    "# ulang setiap kali kamera diubah. Bagian lain boleh disesuaikan manual.\n"
    "# File ini memuat kredensial kamera: mode 600, jangan dibagikan.\n"
    "# =====================================================================\n"
)


@dataclass(frozen=True)
class ApplyOutcome:
    applied: bool
    method: str  # frigate_api | file | file_restart | none
    message: str


def _placeholder_camera() -> dict[str, Any]:
    return {
        "enabled": False,
        "ffmpeg": {"inputs": [{"path": f"rtsp://127.0.0.1:8554/{PLACEHOLDER}", "roles": ["record"]}]},
        "detect": {"enabled": False},
    }


def _parse_resolution(value: str | None) -> tuple[int, int] | None:
    if not value or "x" not in value:
        return None
    try:
        w, h = (int(x) for x in value.lower().split("x", 1))
        return (w, h) if w > 0 and h > 0 else None
    except ValueError:
        return None


def camera_block(row: sqlite3.Row | dict, has_sub: bool) -> dict[str, Any]:
    slug = row["slug"]
    main_input = {
        "path": f"rtsp://127.0.0.1:8554/{slug}",
        "input_args": "preset-rtsp-restream",
        "roles": ["record"] if has_sub else ["record", "detect"],
    }
    inputs = [main_input]
    if has_sub:
        inputs.append({
            "path": f"rtsp://127.0.0.1:8554/{slug}_sub",
            "input_args": "preset-rtsp-restream",
            "roles": ["detect"],
        })

    detect: dict[str, Any] = {"enabled": bool(row["detect_enabled"]), "fps": 5}
    res = _parse_resolution(row["sub_resolution"] if has_sub else row["main_resolution"])
    if res:
        detect["width"], detect["height"] = res

    objects = camera_service.parse_objects(row["detect_objects"])
    track = [label for cat in objects for label in DETECT_LABELS[cat]]
    block: dict[str, Any] = {
        "enabled": True,
        "ffmpeg": {"inputs": inputs},
        "detect": detect,
        "objects": {"track": track},
        "record": {"enabled": bool(row["record_enabled"])},
        "snapshots": {"enabled": bool(row["detect_enabled"])},
        "live": {"streams": {"Utama": slug, **({"Ringan": f"{slug}_sub"} if has_sub else {})}},
    }
    return block


# Pengaturan yang dibuat pengguna di UI Frigate (zona, mask, filter objek,
# review) dipertahankan saat aplikasi menulis ulang blok kamera.
_USER_KEYS = ("zones", "motion", "review")
_USER_OBJECT_KEYS = ("mask", "filters")


def _keep_user_tuning(block: dict[str, Any], old: Any) -> None:
    if not isinstance(old, dict):
        return
    for key in _USER_KEYS:
        if key in old:
            block[key] = copy.deepcopy(old[key])
    old_objects = old.get("objects")
    if isinstance(old_objects, dict):
        for key in _USER_OBJECT_KEYS:
            if key in old_objects:
                block["objects"][key] = copy.deepcopy(old_objects[key])


def build_config(
    base: dict[str, Any],
    rows: list[sqlite3.Row],
    cipher: CredentialCipher,
    retention_days: int,
) -> tuple[dict[str, Any], list[str]]:
    """Kembalikan (config baru, daftar slug yang dilewati karena error)."""
    cfg = copy.deepcopy(base) if base else {}
    streams: dict[str, list[str]] = {}
    cams: dict[str, Any] = {}
    skipped: list[str] = []

    for row in rows:
        try:
            sources = camera_service.build_sources(row, camera_service.credentials(row, cipher))
        except Exception as exc:  # noqa: BLE001
            log.error("Kamera %s dilewati: %s", row["slug"], camera_service.redact(str(exc)))
            skipped.append(row["slug"])
            continue
        streams[row["slug"]] = [sources.main]
        if sources.sub:
            streams[f"{row['slug']}_sub"] = [sources.sub]
        block = camera_block(row, has_sub=sources.sub is not None)
        _keep_user_tuning(block, (cfg.get("cameras") or {}).get(row["slug"]))
        cams[row["slug"]] = block

    go2rtc = cfg.get("go2rtc") if isinstance(cfg.get("go2rtc"), dict) else {}
    go2rtc["streams"] = streams
    cfg["go2rtc"] = go2rtc
    cfg["cameras"] = cams or {PLACEHOLDER: _placeholder_camera()}

    record = cfg.get("record") if isinstance(cfg.get("record"), dict) else {}
    record["enabled"] = True
    for key in ("continuous", "motion"):
        sect = record.get(key) if isinstance(record.get(key), dict) else {}
        sect["days"] = retention_days
        record[key] = sect
    for key in ("alerts", "detections"):
        sect = record.get(key) if isinstance(record.get(key), dict) else {}
        retain = sect.get("retain") if isinstance(sect.get("retain"), dict) else {}
        retain["days"] = retention_days
        retain.setdefault("mode", "motion")
        sect["retain"] = retain
        record[key] = sect
    cfg["record"] = record
    return cfg, skipped


def dump(cfg: dict[str, Any]) -> str:
    return HEADER + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, default_flow_style=False)


def load_base(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("config.yml Frigate bukan mapping YAML")
    return data


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.with_suffix(path.suffix + ".bak")
        backup.write_bytes(path.read_bytes())
        os.chmod(backup, 0o600)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".yml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


async def apply(
    conn: sqlite3.Connection,
    cipher: CredentialCipher,
    frigate: Any,
    config_path: Path,
    retention_days: int,
) -> ApplyOutcome:
    rows = camera_service.list_rows(conn, "active")
    base = load_base(config_path)
    cfg, skipped = build_config(base, rows, cipher, retention_days)
    text = dump(cfg)
    note = f" (dilewati: {', '.join(skipped)})" if skipped else ""

    try:
        status_code, message = await frigate.save_config(text)
    except httpx.HTTPError:
        # Frigate mati/restart: tulis file; Frigate memakainya saat start.
        write_atomic(config_path, text)
        return ApplyOutcome(True, "file",
                            "Frigate tidak terjangkau; config ditulis dan dipakai saat Frigate start" + note)

    if 200 <= status_code < 300:
        # Frigate menulis file sendiri; pastikan mode tetap 600.
        try:
            if config_path.exists():
                os.chmod(config_path, 0o600)
        except OSError:
            pass
        return ApplyOutcome(True, "frigate_api", "Config diterapkan, Frigate restart" + note)

    if status_code in (404, 405):
        # Versi Frigate tanpa endpoint config/save: tulis file lalu restart.
        write_atomic(config_path, text)
        try:
            await frigate.restart()
            return ApplyOutcome(True, "file_restart", "Config ditulis, Frigate restart" + note)
        except httpx.HTTPError:
            return ApplyOutcome(True, "file", "Config ditulis; restart Frigate manual" + note)

    log.error("Frigate menolak config (HTTP %s): %s", status_code, camera_service.redact(message))
    return ApplyOutcome(False, "frigate_api",
                        f"Frigate menolak config: {camera_service.redact(message) or status_code}")
