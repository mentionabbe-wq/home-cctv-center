# Instalasi CasaOS cara mudah: impor satu file yml

Tidak perlu upload kode, tidak perlu `.env`, tidak ada build di server.
CasaOS menarik image jadi dari GitHub (`ghcr.io/mentionabbe-wq/...`).

File yang diimpor: [`casaos/docker-compose.yml`](../casaos/docker-compose.yml)
Alamat mentahnya (untuk disalin):
`https://raw.githubusercontent.com/mentionabbe-wq/home-cctv-center/main/casaos/docker-compose.yml`

## 1. Pasang

1. Buka alamat mentah di atas di browser → pilih semua (`Ctrl+A`) → salin.
2. Dashboard CasaOS → **App Store** → tombol **Custom Install** (biasanya di
   kanan atas) → ikon **Import** → tempel → **Submit**.
3. Tunggu sampai selesai. Pertama kali lama (5–20 menit): CasaOS mengunduh
   Frigate (±1–2 GB) dan aplikasi.

Muncul aplikasi **Home CCTV Center** di dashboard. Status container yang benar:
`cctv-frigate`, `cctv-backend`, `cctv-frontend` berjalan; `cctv-init` berhenti
(exit 0) — itu normal, tugasnya hanya menyiapkan folder.

## 2. Password admin awal

Dibuat acak saat pertama start. Baca salah satu:

- CasaOS **Files** → `DATA` → `AppData` → `home-cctv-center` → `backend` →
  `ADMIN-PASSWORD-AWAL.txt`, atau
- terminal: `cat /DATA/AppData/home-cctv-center/backend/ADMIN-PASSWORD-AWAL.txt`

## 3. Login

1. Buka `http://<IP-CasaOS>:8099` (atau klik ikon aplikasinya di CasaOS).
2. Login `admin` + password dari langkah 2 → wajib ganti password.
   File `ADMIN-PASSWORD-AWAL.txt` terhapus otomatis setelahnya.
3. **System Monitoring** → Database, Frigate, Penyimpanan rekaman harus OK.
4. **Settings → Backup konfigurasi → Buat backup sekarang → Unduh**. Backup
   memuat kunci enkripsi password kamera — simpan di tempat aman.

## 4. Tambah kamera

Ikuti [INSTALL-CASAOS.md — Tahap 0 & Tahap 7](INSTALL-CASAOS.md#tahap-7--tambah-kamera-satu-per-satu)
(buat *Camera Account* Tapo, lalu wizard **Camera Management → + Tambah kamera**).

## 5. Penting: tempat rekaman

Default rekaman disimpan di `/DATA/AppData/home-cctv-center/recordings`, yaitu
**disk sistem yang dipakai bersama aplikasi CasaOS lain**. Karena itu lama
simpan diset **3 hari** (bukan 7). Cek **Storage Management**: di sana tampil
perkiraan berapa hari muat.

Bila disk sistem hampir penuh, Frigate menghapus rekaman tertua; ruang disk
tetap tinggi dan aplikasi lain bisa terganggu. Solusi permanen: HDD tersendiri.
Setelah HDD tersedia di server (mis. di `/mnt/hdd`):

1. CasaOS → aplikasi Home CCTV Center → ⋮ → **Settings**.
2. Ganti semua `/DATA/AppData/home-cctv-center/recordings` (ada di service
   init, frigate, backend) menjadi `/mnt/hdd/cctv`.
3. Ganti `RETENTION_DAYS` menjadi `7` → **Save**.

Rekaman lama di folder sebelumnya tidak dipindahkan otomatis (tidak dihapus
juga); hapus manual bila sudah tidak dibutuhkan.

## 6. Akses dari luar rumah & iPhone

Ikuti [INSTALL-CASAOS.md — Tahap 9 & 10](INSTALL-CASAOS.md#tahap-9--akses-dari-luar-rumah-tailscale),
dengan dua perbedaan:

- `tailscale serve` memakai port **8099**: `sudo tailscale serve --bg 8099`
- `COOKIE_SECURE` diubah di CasaOS (aplikasi → ⋮ → Settings → environment
  `COOKIE_SECURE` = `true` → Save), bukan di `.env`.

## Update aplikasi

Image baru dibangun otomatis setiap ada perubahan di GitHub. Untuk memakainya,
di terminal server:

```bash
docker pull ghcr.io/mentionabbe-wq/home-cctv-center-backend:latest
docker pull ghcr.io/mentionabbe-wq/home-cctv-center-frontend:latest
```

lalu CasaOS → aplikasi → ⋮ → **Settings** → **Save** (container dibuat ulang
dengan image baru). Data kamera, config, dan rekaman ada di folder host,
jadi tidak tersentuh.

## Jangan

- Saat *Uninstall* di CasaOS, jangan pilih hapus data aplikasi bila masih
  ingin menyimpan kamera & rekaman.
- Jangan publikasikan port 5000, 1984, 8554 lewat Settings CasaOS.
- Jangan port-forward 8099 di router; akses luar hanya lewat Tailscale.
