"""Backup konfigurasi dari dalam backend (manual via API & otomatis harian).

Isi arsip: snapshot database (SQLite backup API) + config.yml Frigate.
Rekaman video TIDAK termasuk. Formatnya sama dengan scripts/backup.sh
(tanpa .env, karena backend tidak memegang file .env) sehingga bisa
dipulihkan dengan scripts/restore.sh.
"""

from __future__ import annotations

import io
import os
import re
import sqlite3
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

from app.core.config import Settings

_NAME_RE = re.compile(r"^cctv-config-(auto|manual)?-?\d{8}-\d{6}\.tar\.gz$")


def _rotate(dest: Path, keep: int) -> None:
    files = sorted(dest.glob("cctv-config-*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[keep:]:
        old.unlink(missing_ok=True)


def create_backup(settings: Settings, kind: str = "manual") -> Path:
    dest = settings.backup_dir
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = dest / f"cctv-config-{kind}-{stamp}.tar.gz"

    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        snap = Path(tmp) / "cctv.db"
        if settings.database_path.exists():
            src = sqlite3.connect(settings.database_path)
            dst = sqlite3.connect(snap)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()

        old_umask = os.umask(0o077)
        try:
            with tarfile.open(target, "w:gz") as tar:
                if snap.exists():
                    tar.add(snap, arcname="cctv.db")
                if settings.frigate_config_path.exists():
                    tar.add(settings.frigate_config_path, arcname="frigate-config.yml")
                secrets_file = settings.data_dir / "secrets.json"
                if secrets_file.exists():
                    # Kunci enkripsi password kamera (instalasi tanpa .env).
                    tar.add(secrets_file, arcname="secrets.json")
                info = f"created={stamp}\nkind={kind}\nsource=backend\n".encode()
                ti = tarfile.TarInfo("BACKUP_INFO")
                ti.size = len(info)
                tar.addfile(ti, io.BytesIO(info))
        finally:
            os.umask(old_umask)
    os.chmod(target, 0o600)
    _rotate(dest, settings.backup_keep)
    return target


def list_backups(settings: Settings) -> list[dict]:
    if not settings.backup_dir.is_dir():
        return []
    items = []
    for p in sorted(settings.backup_dir.glob("cctv-config-*.tar.gz"),
                    key=lambda p: p.stat().st_mtime, reverse=True):
        st = p.stat()
        items.append({
            "name": p.name,
            "size_bytes": st.st_size,
            "created_at": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        })
    return items


def is_valid_name(name: str) -> bool:
    return bool(_NAME_RE.match(name))
