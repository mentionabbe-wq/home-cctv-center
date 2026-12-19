-- HOME CCTV CENTER — skema awal (SQLite)
--
-- Migrasi dijalankan otomatis oleh backend saat start (app/core/database.py),
-- berurutan berdasarkan nama file, masing-masing sekali (tabel schema_migrations).
-- Sebelum migrasi diterapkan pada database yang sudah berisi data, backend
-- membuat salinan database lebih dulu. Migrasi TIDAK BOLEH menghapus data
-- kamera/pengguna; perubahan skema berikutnya ditulis sebagai file baru
-- (0002_*.sql, dst.), file lama jangan diubah.

PRAGMA foreign_keys = ON;

-- Pengguna & RBAC: admin (semua), operator (kelola kamera/rekaman), viewer (lihat saja)
CREATE TABLE IF NOT EXISTS users (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    username             TEXT    NOT NULL UNIQUE COLLATE NOCASE
                                 CHECK (length(username) BETWEEN 3 AND 64),
    password_hash        TEXT    NOT NULL,
    role                 TEXT    NOT NULL DEFAULT 'viewer'
                                 CHECK (role IN ('admin', 'operator', 'viewer')),
    is_active            INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 0 CHECK (must_change_password IN (0, 1)),
    failed_logins        INTEGER NOT NULL DEFAULT 0,
    locked_until         TEXT,
    last_login_at        TEXT,
    created_at           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at           TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- Sesi login. Yang disimpan hanya HASH token (token asli hanya ada di cookie).
CREATE TABLE IF NOT EXISTS sessions (
    token_hash   TEXT    PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    last_seen_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    expires_at   TEXT    NOT NULL,
    ip_address   TEXT,
    user_agent   TEXT,
    revoked      INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions (expires_at);

-- Kamera. `slug` = nama stream go2rtc/kamera Frigate (satu-satunya pengenal
-- stream yang pernah dikirim ke frontend). Kredensial disimpan terenkripsi
-- (Fernet, kunci CREDENTIAL_KEY) — tidak pernah plaintext di database.
CREATE TABLE IF NOT EXISTS cameras (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    slug              TEXT    NOT NULL UNIQUE
                              CHECK (slug GLOB '[a-z0-9]*' AND slug NOT GLOB '*[^a-z0-9_]*'
                                     AND length(slug) BETWEEN 2 AND 40),
    name              TEXT    NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    brand             TEXT    NOT NULL DEFAULT 'other'
                              CHECK (brand IN ('tplink', 'bardi', 'other')),
    model             TEXT,
    host              TEXT    NOT NULL,
    -- Cara mengambil video:
    --   rtsp  : RTSP langsung (main_path/sub_path)
    --   onvif : RTSP yang URL-nya ditemukan via ONVIF
    --   tapo  : protokol lokal Tapo lewat go2rtc (tanpa RTSP)
    --   tuya  : cloud Tuya lewat go2rtc (Bardi; bergantung internet)
    source_type       TEXT    NOT NULL DEFAULT 'rtsp'
                              CHECK (source_type IN ('rtsp', 'onvif', 'tapo', 'tuya')),
    rtsp_port         INTEGER NOT NULL DEFAULT 554 CHECK (rtsp_port BETWEEN 1 AND 65535),
    onvif_port        INTEGER CHECK (onvif_port IS NULL OR onvif_port BETWEEN 1 AND 65535),
    main_path         TEXT,
    sub_path          TEXT,
    username_enc      TEXT,
    password_enc      TEXT,
    extra_enc         TEXT,      -- mis. parameter tuya (device_id, token) terenkripsi
    -- Siklus hidup onboarding: draft -> tested -> active (atau disabled)
    status            TEXT    NOT NULL DEFAULT 'draft'
                              CHECK (status IN ('draft', 'tested', 'active', 'disabled')),
    record_enabled    INTEGER NOT NULL DEFAULT 1 CHECK (record_enabled IN (0, 1)),
    detect_enabled    INTEGER NOT NULL DEFAULT 0 CHECK (detect_enabled IN (0, 1)),
    main_resolution   TEXT,
    sub_resolution    TEXT,
    main_codec        TEXT,
    sub_codec         TEXT,
    last_test_at      TEXT,
    last_test_result  TEXT,      -- JSON hasil uji kompatibilitas (tanpa kredensial)
    sort_order        INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

-- Status koneksi kamera terakhir yang terlihat (untuk deteksi offline)
CREATE TABLE IF NOT EXISTS camera_health (
    camera_id      INTEGER PRIMARY KEY REFERENCES cameras (id) ON DELETE CASCADE,
    online         INTEGER NOT NULL DEFAULT 0 CHECK (online IN (0, 1)),
    last_online_at TEXT,
    last_change_at TEXT,
    fps            REAL,
    detail         TEXT
);

-- Audit log: siapa melakukan apa, kapan. Tidak pernah memuat password.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    user_id    INTEGER REFERENCES users (id) ON DELETE SET NULL,
    username   TEXT,
    action     TEXT    NOT NULL,
    target     TEXT,
    detail     TEXT,
    ip_address TEXT,
    success    INTEGER NOT NULL DEFAULT 1 CHECK (success IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log (ts);

-- Pengaturan aplikasi (key/value JSON)
CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
