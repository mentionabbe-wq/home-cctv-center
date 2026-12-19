#!/usr/bin/env bash
# Update aplikasi dengan aman:
#   1. backup konfigurasi
#   2. ambil kode terbaru (bila folder ini repo git)
#   3. tarik image Frigate sesuai FRIGATE_IMAGE, build ulang backend & frontend
#   4. jalankan ulang container yang berubah
#
# Data kamera (database) dan rekaman ada di bind mount ${APPDATA_DIR} dan
# ${RECORDINGS_DIR}; skrip ini TIDAK PERNAH memakai `down -v` atau menghapus
# folder data. Migrasi database berjalan otomatis saat backend start dan
# membackup database lebih dulu bila ada perubahan skema.

source "$(dirname "$0")/lib.sh"
require_env
require_docker

info "1/4 Backup konfigurasi"
"$ROOT_DIR/scripts/backup.sh"

if [[ -d "$ROOT_DIR/.git" ]]; then
  info "2/4 Ambil kode terbaru"
  git -C "$ROOT_DIR" pull --ff-only
else
  info "2/4 Bukan repo git — lewati git pull"
fi

info "3/4 Validasi & build"
compose config --quiet
compose pull frigate
compose build --pull backend frontend

info "4/4 Jalankan ulang"
compose up -d --remove-orphans
compose ps
ok "Update selesai. Rekaman berlanjut otomatis setelah Frigate start."
