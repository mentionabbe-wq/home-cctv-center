#!/usr/bin/env bash
# Pulihkan konfigurasi dari backup buatan scripts/backup.sh.
# Rekaman video TIDAK disentuh.
#
#   scripts/restore.sh /DATA/AppData/home-cctv-center/backups/cctv-config-20260101-031500.tar.gz
#
# Sebelum menimpa, kondisi saat ini dibackup dulu (bisa di-rollback).

source "$(dirname "$0")/lib.sh"
require_env
require_docker

archive="${1:-}"
[[ -f "$archive" ]] || die "Pakai: scripts/restore.sh <file-backup.tar.gz>"

appdata="$(env_get APPDATA_DIR)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

tar -xzf "$archive" -C "$work"
[[ -f "$work/BACKUP_INFO" ]] || die "Bukan file backup HOME CCTV CENTER"
info "Isi backup:"; sed 's/^/    /' "$work/BACKUP_INFO"

read -r -p "Pulihkan backup ini? Layanan backend & Frigate akan direstart. [y/N] " ans
[[ "$ans" =~ ^[yY]$ ]] || die "Dibatalkan"

info "Membackup kondisi saat ini lebih dulu…"
"$ROOT_DIR/scripts/backup.sh"

compose stop backend frigate

if [[ -f "$work/cctv.db" ]]; then
  rm -f "$appdata/backend/cctv.db-wal" "$appdata/backend/cctv.db-shm"
  install -m 600 -o 1000 -g 1000 "$work/cctv.db" "$appdata/backend/cctv.db"
  [[ -f "$work/cctv.db-wal" ]] && install -m 600 -o 1000 -g 1000 "$work/cctv.db-wal" "$appdata/backend/cctv.db-wal"
  ok "Database dipulihkan"
fi
if [[ -f "$work/frigate-config.yml" ]]; then
  install -m 600 -o 1000 -g 1000 "$work/frigate-config.yml" "$appdata/frigate/config.yml"
  ok "Config Frigate dipulihkan"
fi
if [[ -f "$work/secrets.json" ]]; then
  install -m 600 -o 1000 -g 1000 "$work/secrets.json" "$appdata/backend/secrets.json"
  ok "Kunci rahasia otomatis dipulihkan"
fi
if [[ -f "$work/env" ]] && ! cmp -s "$work/env" "$ENV_FILE"; then
  cp "$work/env" "$ENV_FILE.restored"
  chmod 600 "$ENV_FILE.restored"
  warn ".env di backup berbeda dengan .env sekarang. Disimpan sebagai .env.restored."
  warn "Bila CREDENTIAL_KEY berbeda, salin CREDENTIAL_KEY dari .env.restored ke .env"
  warn "agar kredensial kamera di database bisa dibaca, lalu: docker compose up -d"
fi

compose up -d
ok "Selesai. Cek: docker compose ps"
