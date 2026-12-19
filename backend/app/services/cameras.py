"""Repositori kamera + pembuat URL sumber go2rtc.

URL sumber (berisi kredensial) hanya dibuat di backend saat membangkitkan
config Frigate atau menguji koneksi, dan tidak pernah dikembalikan ke klien.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from app.core.crypto import CredentialCipher
from app.core.timeutil import now_iso
from app.models.cameras import CameraCreate, CameraHealth, CameraOut, CameraStreams, CameraUpdate

# Field yang menentukan cara terhubung: mengubahnya membatalkan hasil uji.
CONNECTION_FIELDS = {"host", "source_type", "rtsp_port", "onvif_port", "main_path", "sub_path",
                     "username", "password", "tuya"}

_CAMERA_COLS = (
    "id, slug, name, brand, model, host, source_type, rtsp_port, onvif_port, main_path, sub_path,"
    " username_enc, password_enc, extra_enc, status, record_enabled, detect_enabled, detect_objects,"
    " main_resolution, sub_resolution, main_codec, sub_codec, last_test_at, last_test_result,"
    " sort_order, created_at, updated_at"
)


class CameraNotFound(Exception):
    pass


@dataclass(frozen=True)
class Credentials:
    username: str | None
    password: str | None
    tuya: dict[str, Any] | None


@dataclass(frozen=True)
class StreamSources:
    """URL sumber go2rtc. RAHASIA: berisi kredensial."""

    main: str
    sub: str | None


def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    text = re.sub(r"_+", "_", text)[:36].rstrip("_")
    if len(text) < 2:
        text = f"kamera_{text}".rstrip("_")
    if text.endswith("_sub"):
        text = text[:-4] + "_s"
    return text


def unique_slug(conn: sqlite3.Connection, base: str) -> str:
    slug, n = base, 2
    while conn.execute("SELECT 1 FROM cameras WHERE slug = ?", (slug,)).fetchone():
        slug = f"{base[:36]}_{n}"
        n += 1
    return slug


def get_row(conn: sqlite3.Connection, camera_id: int) -> sqlite3.Row:
    row = conn.execute(f"SELECT {_CAMERA_COLS} FROM cameras WHERE id = ?", (camera_id,)).fetchone()
    if row is None:
        raise CameraNotFound(camera_id)
    return row


def list_rows(conn: sqlite3.Connection, status: str | None = None) -> list[sqlite3.Row]:
    if status:
        return conn.execute(
            f"SELECT {_CAMERA_COLS} FROM cameras WHERE status = ? ORDER BY sort_order, id", (status,)
        ).fetchall()
    return conn.execute(f"SELECT {_CAMERA_COLS} FROM cameras ORDER BY sort_order, id").fetchall()


def has_sub_stream(row: sqlite3.Row | dict) -> bool:
    if row["source_type"] in ("tapo", "tuya"):
        return True
    return bool(row["sub_path"])


def stream_names(row: sqlite3.Row | dict) -> CameraStreams:
    return CameraStreams(main=row["slug"], sub=f"{row['slug']}_sub" if has_sub_stream(row) else None)


def active_stream_names(conn: sqlite3.Connection) -> set[str]:
    names: set[str] = set()
    for row in list_rows(conn, "active"):
        s = stream_names(row)
        names.add(s.main)
        if s.sub:
            names.add(s.sub)
    return names


def credentials(row: sqlite3.Row, cipher: CredentialCipher) -> Credentials:
    extra = cipher.decrypt(row["extra_enc"])
    return Credentials(
        username=cipher.decrypt(row["username_enc"]),
        password=cipher.decrypt(row["password_enc"]),
        tuya=json.loads(extra) if extra else None,
    )


def rtsp_url(host: str, port: int, path: str, creds: Credentials) -> str:
    auth = ""
    if creds.username or creds.password:
        auth = f"{quote(creds.username or '', safe='')}:{quote(creds.password or '', safe='')}@"
    hostpart = f"[{host}]" if ":" in host else host
    return f"rtsp://{auth}{hostpart}:{port}{path}"


def tuya_url(params: dict[str, Any], sub: bool) -> str:
    query: dict[str, str] = {"device_id": params["device_id"]}
    if params.get("mode", "cloud") == "cloud":
        query.update(uid=params["uid"], client_id=params["client_id"],
                     client_secret=params["client_secret"])
    else:
        query.update(email=params["email"], password=params["password"])
    if sub:
        query["resolution"] = "sd"
    return f"tuya://{params['host']}?{urlencode(query)}"


def build_sources(
    row: sqlite3.Row | dict,
    creds: Credentials,
    main_path: str | None = None,
    sub_path: str | None = None,
) -> StreamSources:
    """URL sumber go2rtc untuk kamera. Path dapat di-override (dipakai saat uji)."""
    source = row["source_type"]
    host = row["host"]
    if source in ("rtsp", "onvif"):
        main = main_path or row["main_path"]
        sub = sub_path or row["sub_path"]
        if not main:
            raise ValueError("Path main stream belum diketahui — jalankan uji kompatibilitas")
        port = row["rtsp_port"]
        return StreamSources(
            main=rtsp_url(host, port, main, creds),
            sub=rtsp_url(host, port, sub, creds) if sub else None,
        )
    if source == "tapo":
        if not creds.password:
            raise ValueError("Password Tapo belum diisi")
        auth = quote(creds.password, safe="")
        if creds.username:
            auth = f"{quote(creds.username, safe='')}:{auth}"
        hostpart = f"[{host}]" if ":" in host else host
        return StreamSources(main=f"tapo://{auth}@{hostpart}",
                             sub=f"tapo://{auth}@{hostpart}?subtype=1")
    if source == "tuya":
        if not creds.tuya:
            raise ValueError("Parameter Tuya belum diisi")
        return StreamSources(main=tuya_url(creds.tuya, False), sub=tuya_url(creds.tuya, True))
    raise ValueError(f"Jenis sumber tidak dikenal: {source}")


def redact(text: str) -> str:
    """Hapus kredensial dari URL/pesan sebelum dicatat atau dikirim ke klien."""
    text = re.sub(r"(\b[a-z][a-z0-9+.-]*://)[^/@\s]*@", r"\1***@", text)
    return re.sub(r"(?i)(password|client_secret|uid|email)=[^&\s]+", r"\1=***", text)


def _health(conn: sqlite3.Connection, camera_id: int) -> CameraHealth:
    row = conn.execute(
        "SELECT online, last_online_at, last_change_at, fps, detail FROM camera_health"
        " WHERE camera_id = ?",
        (camera_id,),
    ).fetchone()
    if row is None:
        return CameraHealth()
    return CameraHealth(online=bool(row["online"]), last_online_at=row["last_online_at"],
                        last_change_at=row["last_change_at"], fps=row["fps"], detail=row["detail"])


def parse_objects(value: str | None) -> list[str]:
    allowed = ("person", "vehicle", "animal")
    items = [v for v in (value or "").split(",") if v in allowed]
    return [a for a in allowed if a in items] or ["person"]


def format_objects(values: list[str]) -> str:
    return ",".join(parse_objects(",".join(values)))


def to_out(conn: sqlite3.Connection, row: sqlite3.Row) -> CameraOut:
    return CameraOut(
        id=row["id"],
        slug=row["slug"],
        name=row["name"],
        brand=row["brand"],
        model=row["model"],
        host=row["host"],
        source_type=row["source_type"],
        rtsp_port=row["rtsp_port"],
        onvif_port=row["onvif_port"],
        main_path=row["main_path"],
        sub_path=row["sub_path"],
        has_credentials=bool(row["username_enc"] or row["password_enc"] or row["extra_enc"]),
        status=row["status"],
        record_enabled=bool(row["record_enabled"]),
        detect_enabled=bool(row["detect_enabled"]),
        detect_objects=parse_objects(row["detect_objects"]),
        main_resolution=row["main_resolution"],
        sub_resolution=row["sub_resolution"],
        main_codec=row["main_codec"],
        sub_codec=row["sub_codec"],
        last_test_at=row["last_test_at"],
        last_test_result=json.loads(row["last_test_result"]) if row["last_test_result"] else None,
        streams=stream_names(row),
        health=_health(conn, row["id"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create(conn: sqlite3.Connection, cipher: CredentialCipher, body: CameraCreate) -> int:
    slug = body.slug or unique_slug(conn, slugify(body.name))
    if body.slug and conn.execute("SELECT 1 FROM cameras WHERE slug = ?", (slug,)).fetchone():
        raise ValueError("Slug sudah dipakai kamera lain")
    sort_order = conn.execute("SELECT coalesce(max(sort_order), 0) + 1 FROM cameras").fetchone()[0]
    cur = conn.execute(
        "INSERT INTO cameras (slug, name, brand, model, host, source_type, rtsp_port, onvif_port,"
        " main_path, sub_path, username_enc, password_enc, extra_enc, record_enabled,"
        " detect_enabled, detect_objects, sort_order) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            slug, body.name, body.brand, body.model, body.host, body.source_type, body.rtsp_port,
            body.onvif_port, body.main_path, body.sub_path,
            cipher.encrypt(body.username), cipher.encrypt(body.password),
            cipher.encrypt(body.tuya.model_dump_json()) if body.tuya else None,
            1 if body.record_enabled in (None, True) else 0,
            1 if body.detect_enabled else 0,
            format_objects(body.detect_objects or ["person", "vehicle"]),
            sort_order,
        ),
    )
    return int(cur.lastrowid)


def update(
    conn: sqlite3.Connection, cipher: CredentialCipher, camera_id: int, body: CameraUpdate
) -> tuple[set[str], bool]:
    """Ubah kamera. Mengembalikan (field yang berubah, apakah koneksi berubah)."""
    row = get_row(conn, camera_id)
    data = body.model_dump(exclude_unset=True)
    clear = data.pop("clear_credentials", False)
    sets: dict[str, Any] = {}

    for field in ("name", "brand", "model", "host", "source_type", "rtsp_port", "onvif_port",
                  "main_path", "sub_path"):
        if field in data and data[field] != row[field]:
            if field in ("name", "brand", "host", "source_type", "rtsp_port") and data[field] is None:
                raise ValueError(f"{field} tidak boleh kosong")
            sets[field] = data[field]
    for field in ("record_enabled", "detect_enabled"):
        if field in data and data[field] is not None and int(data[field]) != row[field]:
            sets[field] = 1 if data[field] else 0
    if data.get("detect_objects"):
        value = format_objects(data["detect_objects"])
        if value != row["detect_objects"]:
            sets["detect_objects"] = value

    if clear:
        sets.update(username_enc=None, password_enc=None, extra_enc=None)
    if data.get("username") is not None:
        sets["username_enc"] = cipher.encrypt(data["username"])
    if data.get("password") is not None:
        sets["password_enc"] = cipher.encrypt(data["password"])
    if body.tuya is not None:
        sets["extra_enc"] = cipher.encrypt(body.tuya.model_dump_json())

    changed = set(sets)
    connection_changed = bool(
        changed & (CONNECTION_FIELDS | {"username_enc", "password_enc", "extra_enc"})
    )
    if not sets:
        return set(), False

    if connection_changed:
        # Hasil uji tidak berlaku lagi: kamera harus diuji & diaktifkan ulang.
        sets.update(status="draft", last_test_result=None, last_test_at=None)
    sets["updated_at"] = now_iso()
    cols = ", ".join(f"{k} = ?" for k in sets)
    conn.execute(f"UPDATE cameras SET {cols} WHERE id = ?", (*sets.values(), camera_id))
    return changed, connection_changed


def set_status(conn: sqlite3.Connection, camera_id: int, status: str) -> None:
    conn.execute("UPDATE cameras SET status = ?, updated_at = ? WHERE id = ?",
                 (status, now_iso(), camera_id))


def save_test_result(
    conn: sqlite3.Connection, camera_id: int, result: dict[str, Any], success: bool,
    discovered: dict[str, Any],
) -> None:
    sets: dict[str, Any] = {
        "last_test_at": now_iso(),
        "last_test_result": json.dumps(result, ensure_ascii=False),
        "updated_at": now_iso(),
    }
    row = get_row(conn, camera_id)
    if success:
        sets.update({k: v for k, v in discovered.items() if v is not None})
        if row["status"] in ("draft", "tested"):
            sets["status"] = "tested"
    elif row["status"] == "tested":
        sets["status"] = "draft"
    cols = ", ".join(f"{k} = ?" for k in sets)
    conn.execute(f"UPDATE cameras SET {cols} WHERE id = ?", (*sets.values(), camera_id))
