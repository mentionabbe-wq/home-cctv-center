#!/usr/bin/env bash
# Backup KONFIGURASI (bukan rekaman video):
#   - database aplikasi (pengguna, kamera + kredensial terenkripsi, audit log)
#   - config.yml Frigate
#   - .env (berisi SECRET_KEY & CREDENTIAL_KEY: tanpa kunci ini kredensial
#     kamera di backup tidak bisa dibaca — karena itu file backup ber-mode 600)
#
#   scripts/backup.sh            # simpan ke ${APPDATA_DIR}/backups
#   scripts/backup.sh /mnt/usb   # simpan ke folder lain
#
# Backup lama dirotasi: hanya BACKUP_KEEP terbaru yang disimpan.
# Jadwalkan harian lewat cron, contoh (jam 03:15):
#   15 3 * * * /opt/home-cctv-center/scripts/backup.sh >> /var/log/cctv-backup.log 2>&1

source "$(dirname "$0")/lib.sh"
require_env

appdata="$(env_get APPDATA_DIR)"
keep="$(env_get BACKUP_KEEP 14)"
dest="${1:-$appdata/backups}"
[[ "$keep" =~ ^[0-9]+$ ]] || die "BACKUP_KEEP harus angka"

mkdir -p "$dest"
stamp="$(date +%Y%m%d-%H%M%S)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
umask 077

db="$appdata/backend/cctv.db"
if [[ -f "$db" ]]; then
  # Salinan konsisten memakai SQLite backup API (aman walau backend sedang menulis).
  if docker ps --format '{{.Names}}' | grep -qx cctv-backend; then
    docker exec cctv-backend python -c "
import sqlite3
src = sqlite3.connect('/data/cctv.db')
dst = sqlite3.connect('/data/.backup-tmp.db')
src.backup(dst)
dst.close(); src.close()
"
    mv "$appdata/backend/.backup-tmp.db" "$work/cctv.db"
  else
    # Backend mati: tidak ada penulis aktif, salin file langsung (+ WAL bila ada).
    cp "$db" "$work/cctv.db"
    [[ -f "$db-wal" ]] && cp "$db-wal" "$work/cctv.db-wal"
  fi
  ok "Database disalin"
else
  warn "Database belum ada ($db) — dilewati"
fi

if [[ -f "$appdata/frigate/config.yml" ]]; then
  cp "$appdata/frigate/config.yml" "$work/frigate-config.yml"
  ok "Config Frigate disalin"
fi

if [[ -f "$appdata/backend/secrets.json" ]]; then
  cp "$appdata/backend/secrets.json" "$work/secrets.json"
  ok "Kunci rahasia otomatis disalin"
fi

cp "$ENV_FILE" "$work/env"
printf 'created=%s\nhost=%s\n' "$stamp" "$(hostname)" > "$work/BACKUP_INFO"

archive="$dest/cctv-config-$stamp.tar.gz"
tar -czf "$archive" -C "$work" .
chmod 600 "$archive"
ok "Backup: $archive ($(du -h "$archive" | cut -f1))"

# Rotasi: hapus backup konfigurasi lama melebihi BACKUP_KEEP.
mapfile -t old < <(ls -1t "$dest"/cctv-config-*.tar.gz 2>/dev/null | tail -n +"$((keep + 1))")
for f in "${old[@]}"; do
  rm -f -- "$f"
  info "Backup lama dihapus: $(basename "$f")"
done
