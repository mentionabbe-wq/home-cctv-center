#!/usr/bin/env bash
# Pemeriksaan keamanan di server (HANYA MEMBACA, tidak mengubah apa pun).
#
#   scripts/security-check.sh
#
# Memeriksa hal yang tidak terlihat dari dalam aplikasi: izin file .env,
# port yang terbuka di host, Tailscale Funnel, dan respons nginx tanpa login.
# Keluar dengan kode 1 bila ada temuan GAGAL.

source "$(dirname "$0")/lib.sh"
require_env
set +e   # lanjutkan semua pemeriksaan walau ada yang gagal

FAILS=0
WARNS=0
fail() { printf '\033[1;31m[GAGAL]\033[0m %s\n' "$*"; FAILS=$((FAILS + 1)); }
pass() { printf '\033[1;32m[OK]\033[0m    %s\n' "$*"; }
note() { printf '\033[1;33m[CEK]\033[0m   %s\n' "$*"; WARNS=$((WARNS + 1)); }

APP_PORT="$(env_get APP_PORT 8080)"
APP_BIND="$(env_get APP_BIND 0.0.0.0)"
FRIGATE_UI_BIND="$(env_get FRIGATE_UI_BIND 127.0.0.1)"
APPDATA_DIR="$(env_get APPDATA_DIR)"
BASE="http://127.0.0.1:${APP_PORT}"

echo "== File konfigurasi =="
perm="$(stat -c '%a' "$ENV_FILE" 2>/dev/null)"
if [[ "$perm" == "600" || "$perm" == "400" ]]; then
  pass ".env hanya bisa dibaca pemilik ($perm)"
else
  fail ".env berizin $perm — jalankan: chmod 600 $ENV_FILE"
fi
for key in SECRET_KEY CREDENTIAL_KEY; do
  [[ -n "$(env_get "$key")" ]] && pass "$key terisi" || fail "$key kosong"
done
if [[ -n "$(env_get ADMIN_PASSWORD)" ]]; then
  note "ADMIN_PASSWORD masih ada di .env. Setelah login pertama & ganti password, kosongkan nilainya."
else
  pass "ADMIN_PASSWORD tidak tersimpan di .env"
fi
if [[ -n "$APPDATA_DIR" ]]; then
  for d in backend backups frigate; do
    p="$(stat -c '%a' "$APPDATA_DIR/$d" 2>/dev/null)"
    if [[ -z "$p" ]]; then note "Folder $APPDATA_DIR/$d belum ada"
    elif [[ "$p" == "700" ]]; then pass "$APPDATA_DIR/$d berizin 700"
    else fail "$APPDATA_DIR/$d berizin $p (seharusnya 700)"; fi
  done
fi

echo
echo "== Pengikatan port (.env) =="
if [[ "$FRIGATE_UI_BIND" == "0.0.0.0" || "$FRIGATE_UI_BIND" == "::" ]]; then
  fail "FRIGATE_UI_BIND=$FRIGATE_UI_BIND membuka UI admin Frigate ke semua jaringan. Pakai 127.0.0.1 atau IP LAN."
else
  pass "UI admin Frigate terikat ke $FRIGATE_UI_BIND"
fi
if [[ "$(env_get COOKIE_SECURE false)" == "true" ]]; then
  pass "COOKIE_SECURE=true (cookie sesi hanya lewat HTTPS)"
else
  note "COOKIE_SECURE=false — wajar untuk LAN; aktifkan setelah memakai 'tailscale serve' (docs/REMOTE-ACCESS.md)"
fi
[[ "$APP_BIND" == "127.0.0.1" ]] && pass "Dashboard hanya localhost (akses lewat tailscale serve)" \
  || pass "Dashboard terikat ke $APP_BIND:$APP_PORT (pastikan TIDAK di-port-forward di router)"

echo
echo "== Port yang mendengarkan di host =="
if command -v ss >/dev/null 2>&1; then
  listening="$(ss -tlnH 2>/dev/null | awk '{print $4}')"
  for port in 5000 1984 8554 554; do
    if grep -Eq "(^|[:\]])${port}\$" <<<"$listening"; then
      fail "Port $port terbuka di host (API Frigate/go2rtc/RTSP tanpa autentikasi). Hapus dari 'ports:'."
    else
      pass "Port $port tidak dipublikasikan"
    fi
  done
  if grep -Eq "^(0\.0\.0\.0|\[::\]|\*):8971\$" <<<"$listening"; then
    fail "Port 8971 (UI Frigate) terbuka di semua antarmuka"
  fi
else
  note "Perintah 'ss' tidak ada — lewati pemeriksaan port"
fi
if command -v docker >/dev/null 2>&1; then
  while read -r name ports; do
    [[ -z "$name" ]] && continue
    if grep -Eq '0\.0\.0\.0:(5000|1984|8554|554)->' <<<"$ports"; then
      fail "Container $name mempublikasikan port sensitif: $ports"
    fi
  done < <(docker ps --filter "name=cctv-" --format '{{.Names}} {{.Ports}}' 2>/dev/null)
  for c in cctv-backend cctv-frontend; do
    user="$(docker inspect -f '{{.Config.User}}' "$c" 2>/dev/null)"
    if [[ -z "$user" || "$user" == "root" || "$user" == "0" ]]; then
      note "$c: user container '${user:-default}' (cek: seharusnya non-root)"
    else
      pass "$c berjalan sebagai user $user"
    fi
  done
fi

echo
echo "== Respons tanpa login (lewat nginx :$APP_PORT) =="
if command -v curl >/dev/null 2>&1; then
  code() { curl -s -o /dev/null -m 5 -w '%{http_code}' "$@"; }
  c="$(code "$BASE/api/cameras")"
  [[ "$c" == "401" ]] && pass "/api/cameras → 401" || fail "/api/cameras tanpa login → $c (harus 401)"
  c="$(code "$BASE/live/mse/api/ws?src=x")"
  [[ "$c" == "401" ]] && pass "Live stream tanpa login → 401" || fail "Live stream tanpa login → $c (harus 401)"
  c="$(code "$BASE/vod/x/start/1/end/2/index.m3u8")"
  [[ "$c" == "401" ]] && pass "Playback VOD tanpa login → 401" || fail "Playback VOD tanpa login → $c (harus 401)"
  for path in /api/go2rtc/streams /api/config /api/events; do
    body="$(curl -s -m 5 "$BASE$path")"
    if grep -q "rtsp://" <<<"$body"; then
      fail "$path membocorkan URL kamera!"
    else
      pass "$path tidak membocorkan URL kamera"
    fi
  done
  c="$(code http://127.0.0.1:5000/api/version)"
  [[ "$c" == "000" ]] && pass "API Frigate :5000 tidak terjangkau dari host" \
    || fail "API Frigate :5000 terjangkau dari host (HTTP $c)"
  headers="$(curl -sI -m 5 "$BASE/")"
  for h in Content-Security-Policy X-Frame-Options X-Content-Type-Options; do
    grep -qi "^$h:" <<<"$headers" && pass "Header $h ada" || fail "Header $h tidak ada"
  done
  if grep -qi '^server: nginx/' <<<"$headers"; then
    note "Header Server menampilkan versi nginx"
  fi
else
  note "curl tidak ada — lewati pemeriksaan HTTP"
fi

echo
echo "== Tailscale =="
if command -v tailscale >/dev/null 2>&1; then
  if tailscale status >/dev/null 2>&1; then
    pass "Tailscale terhubung ($(tailscale ip -4 2>/dev/null | head -n1))"
  else
    note "Tailscale terpasang tetapi belum terhubung (sudo tailscale up)"
  fi
  funnel="$(tailscale funnel status 2>/dev/null)"
  if grep -qiE 'funnel on|\(Funnel on\)' <<<"$funnel"; then
    fail "Tailscale FUNNEL aktif — layanan terbuka ke internet publik. Matikan: sudo tailscale funnel reset"
  else
    pass "Tailscale Funnel tidak aktif"
  fi
  serve="$(tailscale serve status 2>/dev/null)"
  if grep -q "https://" <<<"$serve"; then
    pass "tailscale serve (HTTPS) aktif"
  else
    note "tailscale serve belum aktif — disarankan untuk HTTPS di iPhone (docs/REMOTE-ACCESS.md)"
  fi
else
  note "Tailscale belum terpasang di host ini (akses jarak jauh belum tersedia)"
fi

echo
echo "Tidak bisa diperiksa dari server: port-forward/UPnP di router. Pastikan di"
echo "halaman admin router TIDAK ada port-forward ke server ini dan UPnP dimatikan."
echo
if (( FAILS > 0 )); then
  printf '\033[1;31m%d GAGAL\033[0m, %d perlu dicek.\n' "$FAILS" "$WARNS"
  exit 1
fi
printf '\033[1;32mTidak ada temuan GAGAL\033[0m, %d perlu dicek.\n' "$WARNS"
