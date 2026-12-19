from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.core import database
from tests.conftest import MIGRATIONS


def test_migrate_creates_schema_and_is_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "cctv.db"
    assert database.migrate(db, MIGRATIONS) == ["0001", "0002"]
    assert database.migrate(db, MIGRATIONS) == []

    with database.session(db) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "sessions", "cameras", "camera_health", "audit_log", "settings"} <= tables
    assert database.check(db)


def test_new_migration_backs_up_existing_data(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_init.sql").write_text((MIGRATIONS / "0001_init.sql").read_text("utf-8"), encoding="utf-8")
    db = tmp_path / "data" / "cctv.db"
    database.migrate(db, migrations)

    with database.session(db) as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('k', '\"v\"')")

    (migrations / "0002_extra.sql").write_text("CREATE TABLE extra (id INTEGER PRIMARY KEY);")
    assert database.migrate(db, migrations) == ["0002"]

    backups = list(db.parent.glob("pre-migration-*.db"))
    assert len(backups) == 1
    conn = sqlite3.connect(backups[0])
    try:
        assert conn.execute("SELECT value FROM settings WHERE key='k'").fetchone()[0] == '"v"'
    finally:
        conn.close()


def test_failed_migration_rolls_back(tmp_path: Path) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_bad.sql").write_text(
        "CREATE TABLE a (id INTEGER PRIMARY KEY);\nTHIS IS NOT SQL;"
    )
    db = tmp_path / "cctv.db"
    with pytest.raises(sqlite3.Error):
        database.migrate(db, migrations)
    with database.session(db) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "a" not in names
        assert conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 0


def test_camera_slug_constraint(tmp_path: Path) -> None:
    db = tmp_path / "cctv.db"
    database.migrate(db, MIGRATIONS)
    with database.session(db) as conn:
        conn.execute("INSERT INTO cameras (slug, name, host) VALUES ('teras_depan', 'Teras', '10.0.0.5')")
        for bad in ("Teras", "a", "teras-depan", "_x", "kamera 1"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO cameras (slug, name, host) VALUES (?, 'x', 'h')", (bad,))


def test_invalid_migration_name_rejected(tmp_path: Path) -> None:
    (tmp_path / "init.sql").write_text("SELECT 1;")
    with pytest.raises(RuntimeError):
        database.list_migrations(tmp_path)


def test_migration_0002_keeps_existing_cameras(tmp_path: Path) -> None:
    import shutil
    only_first = tmp_path / "m"
    only_first.mkdir()
    shutil.copy(MIGRATIONS / "0001_init.sql", only_first / "0001_init.sql")
    db = tmp_path / "cctv.db"
    database.migrate(db, only_first)
    with database.session(db) as conn:
        conn.execute("INSERT INTO cameras (slug, name, host) VALUES ('teras', 'Teras', '192.168.1.5')")
    assert database.migrate(db, MIGRATIONS) == ["0002"]
    with database.session(db) as conn:
        row = conn.execute("SELECT name, detect_objects FROM cameras WHERE slug='teras'").fetchone()
    assert tuple(row) == ("Teras", "person,vehicle")
    assert list(tmp_path.glob("pre-migration-*.db"))
