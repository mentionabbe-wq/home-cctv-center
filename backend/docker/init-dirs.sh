#!/bin/sh
# Dijalankan SEKALI sebagai root sebelum backend & Frigate start (service "init"
# di casaos/docker-compose.yml). Menyiapkan folder data dan config Frigate awal.
# Tidak pernah menimpa config yang sudah ada dan tidak menyentuh rekaman.
set -e
mkdir -p /appdata/frigate /appdata/backend /appdata/backups /recordings
if [ ! -f /appdata/frigate/config.yml ]; then
  cp /app/frigate-template/config.yml /appdata/frigate/config.yml
  echo "config.yml Frigate awal disalin."
else
  echo "config.yml Frigate sudah ada - tidak diubah."
fi
chown -R 1000:1000 /appdata/backend /appdata/backups
chown 1000:1000 /appdata/frigate /appdata/frigate/config.yml
chmod 700 /appdata/frigate /appdata/backend /appdata/backups
chmod 600 /appdata/frigate/config.yml
echo "Folder data siap."
