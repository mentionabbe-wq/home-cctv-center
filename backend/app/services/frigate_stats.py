"""Ringkasan /api/stats Frigate untuk halaman System Monitoring.

Format stats Frigate berubah antar versi; semua field dibaca defensif dan
yang tidak ada dikembalikan sebagai None — tidak pernah angka karangan.
"""

from __future__ import annotations

from typing import Any


def _num(value: Any) -> float | None:
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def summarize(stats: dict[str, Any], slugs: dict[str, str]) -> dict[str, Any]:
    """`slugs`: slug -> nama kamera (hanya kamera aktif aplikasi)."""
    cams_src = stats.get("cameras") if isinstance(stats.get("cameras"), dict) else stats
    cameras = []
    for slug, name in slugs.items():
        c = cams_src.get(slug) if isinstance(cams_src, dict) else None
        c = c if isinstance(c, dict) else {}
        cameras.append({
            "slug": slug,
            "name": name,
            "camera_fps": _num(c.get("camera_fps")),
            "process_fps": _num(c.get("process_fps")),
            "detection_fps": _num(c.get("detection_fps")),
            "skipped_fps": _num(c.get("skipped_fps")),
            "detection_enabled": c.get("detection_enabled"),
        })

    detectors = []
    for name, d in (stats.get("detectors") or {}).items():
        if isinstance(d, dict):
            detectors.append({"name": name, "inference_speed_ms": _num(d.get("inference_speed"))})

    service = stats.get("service") if isinstance(stats.get("service"), dict) else {}
    cpu = stats.get("cpu_usages") if isinstance(stats.get("cpu_usages"), dict) else {}
    total_cpu = None
    for key in ("frigate.full_system", "full_system"):
        if isinstance(cpu.get(key), dict):
            total_cpu = _num(cpu[key].get("cpu"))
            break

    gpus = []
    for name, g in (stats.get("gpu_usages") or {}).items():
        if isinstance(g, dict):
            gpus.append({"name": name, "gpu_percent": _num(str(g.get("gpu", "")).rstrip("%")),
                         "mem_percent": _num(str(g.get("mem", "")).rstrip("%"))})

    return {
        "version": service.get("version"),
        "uptime_seconds": _num(service.get("uptime")),
        "system_cpu_percent": total_cpu,
        "cameras": cameras,
        "detectors": detectors,
        "gpus": gpus,
    }
