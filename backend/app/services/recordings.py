"""Ringkasan rekaman & penyimpanan dari Frigate.

Frigate yang merekam dan menghapus rekaman (retensi diatur di config Frigate).
Modul ini hanya MEMBACA: tidak ada kode di aplikasi ini yang menghapus file
rekaman. Format respons Frigate dibaca defensif; yang tidak dikenali menjadi
None/kosong, bukan angka karangan.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

MIB = 1024 * 1024
_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def normalize_segments(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for seg in raw:
        try:
            start = float(seg["start_time"])
            end = float(seg["end_time"])
        except (KeyError, TypeError, ValueError):
            continue
        if end <= start:
            continue
        out.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "motion": int(seg.get("motion") or 0),
            "objects": int(seg.get("objects") or 0),
        })
    out.sort(key=lambda s: s["start"])
    return out


def days_from_summary(data: Any, tz: str) -> list[str]:
    """Daftar tanggal (YYYY-MM-DD) yang punya rekaman, dari beberapa bentuk respons Frigate."""
    days: set[str] = set()
    zone = ZoneInfo(tz)

    def take(value: Any) -> None:
        if isinstance(value, str):
            m = _DAY_RE.match(value)
            if m:
                days.add(m.group(1))
        elif isinstance(value, (int, float)) and value > 1e9:
            days.add(datetime.fromtimestamp(value, zone).strftime("%Y-%m-%d"))

    if isinstance(data, dict):
        for key, val in data.items():
            if val:
                take(key)
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                take(item.get("day") if "day" in item else item.get("hour"))
            else:
                take(item)
    return sorted(days)


def storage_summary(
    disk: dict[str, Any],
    frigate_storage: dict[str, Any] | None,
    cameras: dict[str, str],
    retention_days: int,
) -> dict[str, Any]:
    """Gabungkan kapasitas disk + pemakaian per kamera (Frigate) + perkiraan."""
    per_camera = []
    total_rate = 0.0
    rate_known = False
    for slug, name in cameras.items():
        info = (frigate_storage or {}).get(slug) or {}
        usage_mb = info.get("usage")
        rate_mb_h = info.get("bandwidth")
        usage = float(usage_mb) * MIB if isinstance(usage_mb, (int, float)) else None
        daily = float(rate_mb_h) * 24 * MIB if isinstance(rate_mb_h, (int, float)) else None
        if daily is not None:
            total_rate += daily
            rate_known = True
        per_camera.append({"slug": slug, "name": name, "usage_bytes": usage, "daily_bytes": daily})

    daily_total = total_rate if rate_known and total_rate > 0 else None
    needed = daily_total * retention_days if daily_total else None
    recordings_now = sum(c["usage_bytes"] or 0 for c in per_camera)
    free = disk.get("free_bytes") if disk.get("available") else None
    # Ruang yang tersedia untuk rekaman = sisa disk + rekaman yang nantinya didaur ulang.
    capacity_for_recordings = (free + recordings_now) if free is not None else None
    return {
        "disk": disk,
        "retention_days": retention_days,
        "cameras": per_camera,
        "recordings_bytes": recordings_now if frigate_storage else None,
        "daily_bytes": daily_total,
        "needed_for_retention_bytes": needed,
        "days_until_full": (free / daily_total) if (free is not None and daily_total) else None,
        "retention_fits": (needed <= capacity_for_recordings)
        if (needed is not None and capacity_for_recordings is not None) else None,
        "max_retention_days": (capacity_for_recordings / daily_total)
        if (capacity_for_recordings is not None and daily_total) else None,
    }
