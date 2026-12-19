"""Informasi penyimpanan rekaman (HDD).

Backend me-mount folder rekaman read-only: ia hanya MEMBACA pemakaian disk.
Penghapusan rekaman lama dilakukan Frigate sesuai kebijakan retensi.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiskUsage:
    path: str
    available: bool
    total_bytes: int = 0
    used_bytes: int = 0
    free_bytes: int = 0
    used_percent: float = 0.0
    is_mount_point: bool = False
    same_device_as_data: bool = False
    level: str = "unknown"  # ok | warning | critical | unknown

    def to_dict(self) -> dict:
        return asdict(self)


def disk_usage(
    path: Path,
    data_dir: Path,
    warn_percent: int,
    critical_percent: int,
) -> DiskUsage:
    if not path.is_dir():
        return DiskUsage(path=str(path), available=False)

    usage = shutil.disk_usage(path)
    used_percent = round(usage.used / usage.total * 100, 1) if usage.total else 0.0
    if used_percent >= critical_percent:
        level = "critical"
    elif used_percent >= warn_percent:
        level = "warning"
    else:
        level = "ok"

    try:
        same_device = os.stat(path).st_dev == os.stat(data_dir).st_dev
    except OSError:
        same_device = False

    return DiskUsage(
        path=str(path),
        available=True,
        total_bytes=usage.total,
        used_bytes=usage.used,
        free_bytes=usage.free,
        used_percent=used_percent,
        is_mount_point=os.path.ismount(path),
        same_device_as_data=same_device,
        level=level,
    )
