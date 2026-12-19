#!/usr/bin/env bash
# Fungsi bersama untuk skrip HOME CCTV CENTER. Di-source, bukan dijalankan.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"

info()  { printf '\033[1;34m[i]\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m[✓]\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m[!]\033[0m %s\n' "$*" >&2; }
die()   { printf '\033[1;31m[x]\033[0m %s\n' "$*" >&2; exit 1; }

compose() {
  docker compose --project-directory "$ROOT_DIR" -f "$ROOT_DIR/docker-compose.yml" "$@"
}

# Baca satu variabel dari .env tanpa mengeksekusi isinya.
env_get() {
  local key="$1" default="${2:-}"
  local line
  line="$(grep -E "^${key}=" "$ENV_FILE" 2>/dev/null | tail -n1 || true)"
  if [[ -z "$line" ]]; then
    printf '%s' "$default"
  else
    line="${line#*=}"
    line="${line%\"}"; line="${line#\"}"
    printf '%s' "${line:-$default}"
  fi
}

require_env() {
  [[ -f "$ENV_FILE" ]] || die ".env belum ada. Jalankan: scripts/setup.sh"
}

require_docker() {
  command -v docker >/dev/null 2>&1 || die "Docker tidak ditemukan"
  docker compose version >/dev/null 2>&1 || die "Plugin 'docker compose' tidak ditemukan"
}
