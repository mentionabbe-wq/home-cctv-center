from __future__ import annotations

import base64
import os
import sqlite3
from pathlib import Path

import yaml

from app.core import database
from app.core.config import Settings
from app.core.crypto import CredentialCipher
from app.services import frigate_config, monitor
from tests.conftest import MIGRATIONS, REPO_ROOT


def _cipher() -> CredentialCipher:
    return CredentialCipher(base64.urlsafe_b64encode(os.urandom(32)).decode())


def _row(cipher: CredentialCipher, **kw) -> dict:
    base = {"id": 1, "slug": "garasi", "host": "192.168.1.50", "source_type": "rtsp",
            "rtsp_port": 554, "main_path": "/stream1", "sub_path": None,
            "username_enc": cipher.encrypt("admin"), "password_enc": cipher.encrypt("a{b}$c"),
            "extra_enc": None, "record_enabled": 1, "detect_enabled": 1, "detect_objects": "person,vehicle",
            "main_resolution": "1920x1080", "sub_resolution": None}
    base.update(kw)
    return base


def test_empty_keeps_placeholder_and_retention() -> None:
    base = yaml.safe_load((REPO_ROOT / "frigate" / "config.yml").read_text(encoding="utf-8"))
    cfg, skipped = frigate_config.build_config(base, [], _cipher(), retention_days=10)
    assert skipped == []
    assert list(cfg["cameras"]) == ["_placeholder"]
    assert cfg["cameras"]["_placeholder"]["enabled"] is False
    assert cfg["record"]["continuous"]["days"] == 10
    assert cfg["record"]["alerts"]["retain"]["days"] == 10
    assert cfg["model"]["path"].endswith("ssdlite_mobilenet_v2.xml")


def test_without_sub_stream_main_used_for_detect_and_braces_encoded() -> None:
    c = _cipher()
    cfg, _ = frigate_config.build_config({}, [_row(c)], c, 7)
    src = cfg["go2rtc"]["streams"]["garasi"][0]
    # Kurung kurawal/$ dienkode: tidak memicu substitusi variabel Frigate/go2rtc.
    assert src == "rtsp://admin:a%7Bb%7D%24c@192.168.1.50:554/stream1"
    assert "garasi_sub" not in cfg["go2rtc"]["streams"]
    inputs = cfg["cameras"]["garasi"]["ffmpeg"]["inputs"]
    assert len(inputs) == 1 and inputs[0]["roles"] == ["record", "detect"]
    assert cfg["cameras"]["garasi"]["detect"]["width"] == 1920


def test_tapo_source_urls() -> None:
    c = _cipher()
    row = _row(c, source_type="tapo", username_enc=None, password_enc=c.encrypt("cloud pw"))
    cfg, _ = frigate_config.build_config({}, [row], c, 7)
    assert cfg["go2rtc"]["streams"]["garasi"] == ["tapo://cloud%20pw@192.168.1.50"]
    assert cfg["go2rtc"]["streams"]["garasi_sub"] == ["tapo://cloud%20pw@192.168.1.50?subtype=1"]


def test_broken_camera_skipped_not_fatal() -> None:
    c = _cipher()
    cfg, skipped = frigate_config.build_config({}, [_row(c, main_path=None)], c, 7)
    assert skipped == ["garasi"] and "_placeholder" in cfg["cameras"]


def test_write_atomic_keeps_backup_and_mode(tmp_path: Path) -> None:
    p = tmp_path / "config.yml"
    p.write_text("lama: 1\n", encoding="utf-8")
    frigate_config.write_atomic(p, "baru: 2\n")
    assert p.read_text(encoding="utf-8") == "baru: 2\n"
    assert (tmp_path / "config.yml.bak").read_text(encoding="utf-8") == "lama: 1\n"
    if os.name == "posix":
        assert (p.stat().st_mode & 0o777) == 0o600


def _settings_with_db(tmp_path: Path) -> Settings:
    s = Settings(secret_key="x" * 48, credential_key=base64.urlsafe_b64encode(os.urandom(32)).decode(),
                 data_dir=tmp_path, migrations_dir=MIGRATIONS)
    database.migrate(s.database_path, MIGRATIONS)
    conn = sqlite3.connect(s.database_path)
    conn.execute("INSERT INTO cameras (slug, name, host, status, main_path)"
                 " VALUES ('teras', 'Teras', '192.168.1.2', 'active', '/stream1')")
    conn.commit()
    conn.close()
    return s


def _health(s: Settings):
    conn = sqlite3.connect(s.database_path)
    try:
        return conn.execute("SELECT online, detail FROM camera_health").fetchone(), [
            r[0] for r in conn.execute("SELECT action FROM audit_log ORDER BY id")]
    finally:
        conn.close()


def test_monitor_online_offline_transitions(tmp_path: Path) -> None:
    s = _settings_with_db(tmp_path)
    monitor.update_health(s, {"cameras": {"teras": {"camera_fps": 15.0}}})
    (online, _), actions = _health(s)
    assert online == 1 and actions == []  # status awal tidak dicatat sebagai perubahan

    monitor.update_health(s, None)  # Frigate tidak terjangkau
    (online, detail), actions = _health(s)
    assert online == 0 and "Frigate" in detail and actions == ["camera.offline"]

    monitor.update_health(s, {"teras": {"camera_fps": 5}})  # format stats lama
    (online, _), actions = _health(s)
    assert online == 1 and actions[-1] == "camera.online"


def test_detect_objects_per_camera() -> None:
    c = _cipher()
    cfg, _ = frigate_config.build_config({}, [_row(c, detect_objects="animal,person")], c, 7)
    assert cfg["cameras"]["garasi"]["objects"]["track"] == ["person", "cat", "dog", "bird"]
    cfg, _ = frigate_config.build_config({}, [_row(c, detect_objects="bogus")], c, 7)
    assert cfg["cameras"]["garasi"]["objects"]["track"] == ["person"]


def test_user_zones_and_masks_survive_rebuild() -> None:
    c = _cipher()
    old = {"cameras": {"garasi": {
        "zones": {"pintu": {"coordinates": "0,0,10,0,10,10"}},
        "motion": {"mask": ["0,0,50,0,50,50"]},
        "objects": {"track": ["dog"], "filters": {"person": {"min_score": 0.6}}},
        "detect": {"enabled": False},
    }}}
    cfg, _ = frigate_config.build_config(old, [_row(c)], c, 7)
    cam = cfg["cameras"]["garasi"]
    assert cam["zones"] == old["cameras"]["garasi"]["zones"]
    assert cam["motion"] == {"mask": ["0,0,50,0,50,50"]}
    assert cam["objects"]["filters"] == {"person": {"min_score": 0.6}}
    assert cam["objects"]["track"] == ["person", "car", "motorcycle", "bicycle", "bus", "truck"]
    assert cam["detect"]["enabled"] is True  # nilai dari aplikasi tetap menang
