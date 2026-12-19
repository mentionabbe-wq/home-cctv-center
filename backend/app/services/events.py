"""Event deteksi (dari Frigate) dan periode gerakan (dari segmen rekaman).

Frigate membuat *event* hanya untuk objek yang dikenali model (orang,
kendaraan, hewan). Gerakan tanpa objek tidak menjadi event; periode gerakan
diambil dari tanda `motion` pada segmen rekaman.
"""

from __future__ import annotations

import re
from typing import Any

from app.models.cameras import DETECT_LABELS

EVENT_ID_RE = re.compile(r"^[0-9]{9,11}\.[0-9]{1,6}-[a-z0-9]{4,12}$")
LABEL_CATEGORY = {label: cat for cat, labels in DETECT_LABELS.items() for label in labels}


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_event(ev: dict[str, Any], names: dict[str, str]) -> dict[str, Any] | None:
    camera = ev.get("camera")
    event_id = ev.get("id")
    start = _num(ev.get("start_time"))
    if camera not in names or not isinstance(event_id, str) or not EVENT_ID_RE.match(event_id) or start is None:
        return None
    data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
    score = _num(data.get("top_score")) or _num(ev.get("top_score")) or _num(data.get("score")) or _num(ev.get("score"))
    label = str(ev.get("label") or "")
    return {
        "id": event_id,
        "camera": camera,
        "camera_name": names[camera],
        "label": label,
        "category": LABEL_CATEGORY.get(label, "other"),
        "sub_label": ev.get("sub_label") if isinstance(ev.get("sub_label"), str) else None,
        "score": round(score, 3) if score is not None else None,
        "start": start,
        "end": _num(ev.get("end_time")),
        "zones": [z for z in (ev.get("zones") or []) if isinstance(z, str)],
        "has_snapshot": bool(ev.get("has_snapshot")),
        "has_clip": bool(ev.get("has_clip")),
    }


def motion_periods(segments: list[dict[str, Any]], gap: float = 30.0) -> list[dict[str, Any]]:
    """Gabungkan segmen bergerak yang berdekatan (jeda <= gap detik) menjadi periode."""
    periods: list[dict[str, Any]] = []
    for seg in sorted(segments, key=lambda s: s["start"]):
        if seg.get("motion", 0) <= 0 and seg.get("objects", 0) <= 0:
            continue
        last = periods[-1] if periods else None
        if last and seg["start"] - last["end"] <= gap:
            last["end"] = max(last["end"], seg["end"])
            last["motion"] += seg.get("motion", 0)
            last["objects"] += seg.get("objects", 0)
        else:
            periods.append({"start": seg["start"], "end": seg["end"],
                            "motion": seg.get("motion", 0), "objects": seg.get("objects", 0)})
    return periods
