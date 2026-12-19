"""Database SQLite dan runner migrasi.

- Migrasi = file SQL berurutan di database/migrations (0001_*.sql, ...).
- Tiap migrasi diterapkan sekali dan dicatat di tabel schema_migrations.
- Sebelum menerapkan migrasi pada DB yang sudah ada isinya, DB disalin dulu
  (sqlite backup API, aman walau sedang dipakai) ke data_dir/pre-migration-*.db.
- Mode WAL: pembaca tidak memblokir penulis; tahan crash/listrik padam.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

log = logging.getLogger(__name__)

_MIGRATION_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def connect(db_path: Path) -> sqlite3.Connection:
    # check_same_thread=False: satu koneksi per request, dipakai berurutan oleh
    # dependency (threadpool) lalu endpoint async (event loop) — tidak paralel.
    conn = sqlite3.connect(db_path, timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


@contextmanager
def session(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Satu transaksi tulis (BEGIN IMMEDIATE): semua berhasil atau semua batal."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def list_migrations(migrations_dir: Path) -> list[tuple[str, Path]]:
    if not migrations_dir.is_dir():
        raise RuntimeError(f"Folder migrasi tidak ditemukan: {migrations_dir}")
    found: list[tuple[str, Path]] = []
    for path in sorted(migrations_dir.iterdir()):
        match = _MIGRATION_RE.match(path.name)
        if match:
            found.append((match.group(1), path))
        elif path.suffix == ".sql":
            raise RuntimeError(f"Nama file migrasi tidak valid: {path.name}")
    versions = [v for v, _ in found]
    if len(versions) != len(set(versions)):
        raise RuntimeError("Ada nomor versi migrasi ganda")
    return found


def _has_user_tables(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' AND name != 'schema_migrations'"
    ).fetchone()
    return bool(row[0])


def _backup_before_migration(conn: sqlite3.Connection, db_path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = db_path.with_name(f"pre-migration-{stamp}.db")
    dest = sqlite3.connect(target)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    return target


def migrate(db_path: Path, migrations_dir: Path) -> list[str]:
    """Terapkan migrasi yang belum ada. Mengembalikan daftar versi yang baru diterapkan."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    migrations = list_migrations(migrations_dir)
    applied_now: list[str] = []

    with session(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version TEXT PRIMARY KEY,"
            " name TEXT NOT NULL,"
            " applied_at TEXT NOT NULL)"
        )
        done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        pending = [(v, p) for v, p in migrations if v not in done]
        if not pending:
            return applied_now

        if _has_user_tables(conn):
            backup = _backup_before_migration(conn, db_path)
            log.info("Backup sebelum migrasi: %s", backup)

        for version, path in pending:
            sql = path.read_text(encoding="utf-8")
            log.info("Menerapkan migrasi %s", path.name)
            # executescript melakukan COMMIT implisit di awal; bungkus manual
            # agar satu migrasi = satu transaksi (gagal -> rollback total).
            try:
                conn.executescript(
                    "BEGIN;\n"
                    + sql
                    + "\nINSERT INTO schema_migrations (version, name, applied_at) VALUES ("
                    + f"'{version}', '{path.name}', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));\n"
                    + "COMMIT;"
                )
            except sqlite3.Error:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                log.exception("Migrasi %s gagal — database tidak diubah", path.name)
                raise
            applied_now.append(version)

    return applied_now


def check(db_path: Path) -> bool:
    """Pemeriksaan ringan: DB bisa dibuka dan integritas cepat OK."""
    try:
        with session(db_path) as conn:
            row = conn.execute("PRAGMA quick_check").fetchone()
            return row is not None and row[0] == "ok"
    except sqlite3.Error:
        log.exception("Pemeriksaan database gagal")
        return False
