#!/usr/bin/env bash
# Persiapan awal di server: membuat .env dengan rahasia acak, memeriksa
# Docker, folder data (SSD) dan folder rekaman (HDD).
#
#   sudo scripts/setup.sh
#
# Aman dijalankan ulang: .env yang sudah ada TIDAK ditimpa.

source "$(dirname "$0")/lib.sh"

require_docker

gen_secret() { head -c 48 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }
gen_fernet() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n'; }
gen_password() { head -c 18 /dev/urandom | base64 | tr '+/' 'xy' | tr -d '=\n'; }

if [[ -f "$ENV_FILE" ]]; then
  info ".env sudah ada — tidak diubah."
else
  cp "$ROOT_DIR/.env.example" "$ENV_FILE"
  admin_pw="$(gen_password)"
  sed -i \
    -e "s|^SECRET_KEY=.*|SECRET_KEY=$(gen_secret)|" \
    -e "s|^CREDENTIAL_KEY=.*|CREDENTIAL_KEY=$(gen_fernet)|" \
    -e "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=${admin_pw}|" \
    "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  ok ".env dibuat dengan SECRET_KEY, CREDENTIAL_KEY dan password admin acak."
  warn "Password admin awal: ${admin_pw}"
  warn "Catat sekarang, lalu ganti setelah login pertama."
  warn "Simpan juga salinan CREDENTIAL_KEY di tempat aman (password manager)."
fi

appdata="$(env_get APPDATA_DIR)"
recordings="$(env_get RECORDINGS_DIR)"
[[ -n "$appdata" ]] || die "APPDATA_DIR kosong di .env"
[[ -n "$recordings" ]] || die "RECORDINGS_DIR kosong di .env"

mkdir -p "$appdata" "$recordings"
ok "Folder data   : $appdata"
ok "Folder rekaman: $recordings"

# Rekaman sebaiknya di HDD tersendiri, bukan di disk sistem.
rec_dev="$(df -P "$recordings" | awk 'NR==2 {print $1}')"
app_dev="$(df -P "$appdata" | awk 'NR==2 {print $1}')"
if [[ "$rec_dev" == "$app_dev" ]]; then
  warn "Folder rekaman berada di disk yang SAMA dengan data sistem ($rec_dev)."
  warn "Rekaman 24/7 bisa memenuhi SSD sistem. Mount HDD ke $recordings dulu"
  warn "(lihat README bagian 'Menyiapkan HDD rekaman'), lalu jalankan ulang skrip ini."
else
  ok "Rekaman di disk terpisah: $rec_dev"
  df -h "$recordings" | awk 'NR==2 {printf "    total %s, terpakai %s, sisa %s (%s)\n", $2, $3, $4, $5}'
fi

if [[ -e /dev/dri/renderD128 ]]; then
  ok "Intel iGPU terdeteksi (/dev/dri/renderD128). Pertimbangkan docker-compose.igpu.yml"
  ok "dan detectors.ov.device: GPU (lihat docs/DETECTION.md)."
else
  info "iGPU tidak terdeteksi: deteksi AI memakai OpenVINO di CPU (tetap didukung)."
fi

info "Validasi docker-compose.yml…"
compose config --quiet && ok "docker-compose.yml valid."

cat <<EOF

Langkah berikutnya:
  docker compose up -d --build
  docker compose ps
Lalu buka http://<IP-server>:$(env_get APP_PORT 8080)
EOF
