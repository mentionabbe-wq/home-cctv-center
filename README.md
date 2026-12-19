# HOME CCTV CENTER

NVR & manajemen CCTV *self-hosted* untuk rumah: live view, rekaman 24/7 dengan
retensi 7 hari, playback, manajemen penyimpanan, dan deteksi AI (orang,
kendaraan, hewan). Dibangun di atas **Frigate** (dengan **go2rtc** bawaan dan
FFmpeg), backend **FastAPI**, dan frontend **React + TypeScript + Tailwind**.
Akses jarak jauh hanya lewat **Tailscale**.

> Status: **Fase 6 (semua fase selesai)** — dashboard live, wizard kamera,
> rekaman 24/7 + playback, manajemen storage, deteksi AI per kamera dengan
> riwayat event, aplikasi iPhone (Home Screen), akses jarak jauh lewat
> Tailscale, dan pengujian keamanan. Lihat [Peta jalan](#peta-jalan) dan
> [Daftar verifikasi di server](#verifikasi-di-server).

## Arsitektur

```
 iPhone / laptop ──(LAN atau Tailscale)──► :8080  frontend (nginx, non-root)
                                               │
                         /api/* ───────────────┼──► backend (FastAPI, UID 1000)
                                               │       ├─ SQLite  (SSD)
                                               │       ├─ menulis config Frigate
                                               │       └─ API internal Frigate :5000
                /live/(mse|webrtc)/api/ws ─────┴──► frigate :5000 → go2rtc
                 (hanya setelah backend                 │  (dicek per koneksi
                  memverifikasi sesi)                   │   via auth_request)
                                                        ▼
 Kamera WiFi ◄── 1 koneksi per stream ── go2rtc ──► Frigate: rekam (main stream,
 (Tapo/Bardi)                                       copy) + deteksi (substream)
                                                        │
                                                        ▼  HDD /media/frigate
```

Keputusan desain:

| Keputusan | Alasan |
|---|---|
| go2rtc **bawaan Frigate** (tanpa container go2rtc terpisah) | Satu proses lebih sedikit; Frigate & browser berbagi satu koneksi ke kamera (restream), penting untuk kamera WiFi yang lemah. |
| Substream untuk live & deteksi, main stream untuk rekaman tanpa transcode | Beban CPU minimal. Audio diubah ke AAC (ringan) karena G.711 dari Tapo tidak bisa masuk MP4. |
| SQLite, tanpa container DB | 4 kamera & sedikit pengguna; lebih ringan dan lebih sedikit titik gagal. Skema SQL standar → bisa pindah ke PostgreSQL. |
| Tanpa MQTT | Event dibaca langsung dari API Frigate; satu layanan lebih sedikit. |
| Port 5000 Frigate, 1984 go2rtc, 8554 RTSP **tidak dipublikasikan** | API tersebut tidak berautentikasi / memuat URL kamera. |
| Kredensial kamera terenkripsi (Fernet) di DB, tidak pernah dikirim ke frontend | Frontend hanya mengenal *nama stream* (`slug`). |
| Data di bind mount (`APPDATA_DIR` di SSD, `RECORDINGS_DIR` di HDD) | Update/rebuild container tidak pernah menyentuh data; mudah dibackup. |

## Kebutuhan

- Server Linux (CasaOS / Debian / Ubuntu, bisa di VM atau LXC Proxmox),
  CPU Intel, RAM ≥ 8 GB.
- Docker Engine 24+ dengan plugin `docker compose`.
- SSD untuk sistem/data aplikasi, **HDD terpisah untuk rekaman**.
- Kamera dengan IP tetap (DHCP reservation di router).

Perkiraan ruang rekaman 24/7 (main stream, tergantung bitrate kamera):

| Bitrate per kamera | 1 kamera / hari | 4 kamera × 7 hari |
|---|---|---|
| 1 Mbps (720p) | ±10,8 GB | ±300 GB |
| 2 Mbps (1080p/2K) | ±21,6 GB | ±600 GB |
| 4 Mbps (2K/3MP) | ±43,2 GB | ±1,2 TB |

## Instalasi

### 1. Menyiapkan HDD rekaman

```bash
lsblk -f                                  # cari HDD, mis. /dev/sdb1
sudo mkdir -p /mnt/hdd
sudo blkid /dev/sdb1                      # catat UUID
echo 'UUID=<uuid> /mnt/hdd ext4 defaults,nofail,noatime 0 2' | sudo tee -a /etc/fstab
sudo mount -a && df -h /mnt/hdd
sudo mkdir -p /mnt/hdd/cctv
```

`nofail` membuat server tetap boot bila HDD bermasalah. Bila HDD tidak
ter-mount, folder `/mnt/hdd/cctv` akan berada di SSD — `scripts/setup.sh` dan
halaman System Monitoring memperingatkan kondisi ini.

### 2. Ambil kode & konfigurasi

```bash
sudo git clone <repo-anda> /opt/home-cctv-center
cd /opt/home-cctv-center
sudo scripts/setup.sh        # membuat .env dengan rahasia acak, memeriksa disk
sudo nano .env               # cek APPDATA_DIR, RECORDINGS_DIR, TZ
```

Isi `.env` dijelaskan di [.env.example](.env.example). Wajib: `SECRET_KEY`,
`CREDENTIAL_KEY`, `ADMIN_PASSWORD` (dibuat otomatis oleh `setup.sh`).
**Simpan salinan `CREDENTIAL_KEY`** — tanpa kunci ini password kamera di
database tidak bisa dibaca.

### 3. Jalankan

```bash
sudo docker compose up -d --build
sudo docker compose ps          # tunggu semua "healthy" (Frigate ±1–3 menit)
```

Buka `http://<IP-server>:8080` → menu **System Monitoring** harus menunjukkan
Database, Frigate, dan Penyimpanan rekaman **OK**.

Password admin UI Frigate (opsional, untuk debugging lanjutan):

```bash
sudo docker logs cctv-frigate 2>&1 | grep -i -A2 password
```

UI Frigate hanya di `127.0.0.1:8971`. Dari laptop: `ssh -L 8971:127.0.0.1:8971 user@server`
lalu buka `https://localhost:8971`.

### CasaOS

**Cara mudah:** CasaOS → App Store → Custom Install → Import isi
[`casaos/docker-compose.yml`](casaos/docker-compose.yml) — tanpa upload kode,
tanpa `.env`, tanpa build. Panduan: [docs/CASAOS-IMPORT.md](docs/CASAOS-IMPORT.md).

**Cara manual** (kode di server, build sendiri):
[docs/INSTALL-CASAOS.md](docs/INSTALL-CASAOS.md).

- Jalankan perintah di atas lewat SSH. Container tampil di dashboard CasaOS,
  tetapi kelola hanya lewat `docker compose`/skrip — jangan Uninstall/Update
  dari UI CasaOS.
- *Custom Install* (impor `docker-compose.yml`) TIDAK disarankan: CasaOS tidak
  membaca `.env` dan tidak membangun image lokal dengan baik.

Folder data mengikuti konvensi CasaOS: `/DATA/AppData/home-cctv-center`.

### Proxmox

- **VM:** beri ≥ 4 vCPU, 8 GB RAM, pass-through HDD (`qm set <id> -scsi1 /dev/disk/by-id/...`).
  Tanpa passthrough iGPU, deteksi AI tetap jalan di CPU (OpenVINO).
- **LXC (privileged atau dengan nesting):** lebih ringan dan iGPU mudah dibagikan
  (bind `/dev/dri`). Lihat [docs/DETECTION.md](docs/DETECTION.md).

## Operasional

| Tugas | Perintah |
|---|---|
| Status | `docker compose ps` |
| Log | `docker compose logs -f backend` / `docker logs -f cctv-frigate` |
| Backup konfigurasi | `sudo scripts/backup.sh` (backend juga membuat backup otomatis tiap hari jam 03:00) |
| Restore | `sudo scripts/restore.sh <file.tar.gz>` |
| Update aman | `sudo scripts/update.sh` |
| Restart | `docker compose restart` |

- **Restart server:** semua container ber-`restart: unless-stopped`, jadi
  rekaman berlanjut otomatis setelah boot.
- **Update** tidak menghapus kamera maupun rekaman: data ada di bind mount, dan
  `update.sh` selalu membackup dulu. Jangan pakai `docker compose down -v`.
- **Backup otomatis harian** (cron):
  `15 3 * * * /opt/home-cctv-center/scripts/backup.sh >> /var/log/cctv-backup.log 2>&1`
  Backup berisi `.env` (rahasia) → simpan salinannya di luar server dengan aman.

## Retensi rekaman

- Rekaman 24/7 disimpan **7 hari** (`RETENTION_DAYS`), dalam segmen pendek.
  Frigate menghapus segmen yang lebih tua dari retensi setiap jam.
- Rekaman di dalam jendela 7 hari tidak dihapus oleh kebijakan retensi.
- **Pengecualian yang perlu diketahui:** bila HDD benar-benar penuh (sisa < ±1
  jam rekaman), Frigate menghapus rekaman **tertua** agar rekaman baru tetap
  berjalan. Karena itu aplikasi memberi peringatan pada 85% dan 95%
  (`STORAGE_WARN_PERCENT`, `STORAGE_CRITICAL_PERCENT`). Pastikan kapasitas
  HDD cukup (lihat tabel di atas).
- Halaman **Storage Management** menghitung kebutuhan retensi dari bitrate
  rekaman per kamera (data Frigate) dan memberi tahu bila HDD tidak cukup untuk
  7 hari, berikut perkiraan berapa hari yang muat.
- Aplikasi ini **tidak punya fitur hapus rekaman**: semua penghapusan dilakukan
  Frigate sesuai retensi. Menghapus/menonaktifkan kamera tidak menghapus
  rekamannya.

## Playback

- Menu **Recordings**: status rekaman per kamera (sedang merekam, segmen
  terakhir, jumlah hari tersimpan) dan pencarian per kamera/tanggal/jam.
- Menu **Playback**: pilih kamera dan tanggal, klik timeline 24 jam atau 1 jam.
  Bagian tanpa rekaman (kamera mati/offline) dilewati otomatis; jam di layar
  tetap jam asli kejadian.
- Video diputar sebagai HLS dari Frigate (`/vod/...`) tanpa transcoding. nginx
  memeriksa setiap request ke backend: sesi login, kamera terdaftar, rentang
  maks 3 jam. Endpoint Frigate lain tidak bisa dijangkau.
- **Unduh**: MP4 1–30 menit mulai posisi saat ini (dipotong Frigate, tercatat
  di audit log). **Snapshot**: PNG dari frame yang sedang tampil.

## Deteksi & Security Events

- Deteksi AI diaktifkan **per kamera** (Camera Management → Ubah → Deteksi AI)
  dengan pilihan kategori: **Orang**, **Kendaraan** (mobil, motor, sepeda, bus,
  truk), **Hewan** (kucing, anjing, burung). Menyimpan perubahan pada kamera aktif
  langsung menulis ulang config Frigate.
- Deteksi berjalan di **sub stream, 5 fps** dengan OpenVINO; rekaman tetap main
  stream tanpa transcode. Lihat [docs/DETECTION.md](docs/DETECTION.md).
- Menu **Security Events**: daftar event per tanggal dengan thumbnail, label,
  tingkat keyakinan, durasi; filter kamera & kategori; klik untuk snapshot besar
  dan tombol **Putar rekaman** (mulai 5 detik sebelum kejadian). Tab **Gerakan**
  menampilkan periode gerakan dari rekaman, termasuk gerakan yang tidak
  dikenali sebagai objek.
- Dashboard menampilkan kartu **Deteksi terbaru**.
- Event & snapshot disimpan Frigate 7 hari (sama dengan retensi rekaman).
  Gambar event diambil lewat backend, hanya untuk kamera yang terdaftar.

## Keamanan

- Login wajib. Password di-hash **Argon2id**; akun terkunci 15 menit setelah 5
  kali gagal (plus batas 10 percobaan/menit per IP di nginx). Password minimal
  10 karakter; admin awal wajib ganti password saat login pertama.
- Sesi: cookie `HttpOnly` + `SameSite=Strict` (+ `Secure` bila `COOKIE_SECURE=true`),
  hanya hash token yang disimpan di DB, logout & ganti password mencabut sesi.
- CSRF: request yang mengubah data wajib membawa header `X-Requested-With: cctv`;
  backend tidak mengizinkan CORS.
- RBAC: **admin** (semua, termasuk pengguna, audit log, backup), **operator**
  (kelola & uji kamera), **viewer** (lihat saja).
- Audit log untuk login, perubahan pengguna/kamera, uji kamera, backup, dan
  kamera online/offline — tanpa password.
- Live stream hanya via proxy nginx yang memverifikasi sesi ke backend untuk
  setiap koneksi; endpoint go2rtc yang memuat URL kamera tidak pernah di-proxy.
- Tidak ada port kamera/RTSP/API internal yang dipublikasikan. Container
  backend & frontend berjalan non-root, tanpa capability Linux,
  `no-new-privileges`; filesystem frontend read-only.
- **Perangkat yang sedang login** (Settings): lihat semua sesi akun Anda dan
  keluarkan perangkat lain, mis. bila HP hilang. Login ulang di browser yang
  sama otomatis mencabut sesi lamanya.
- **Pemeriksaan keamanan** (Settings, admin): jalur akses saat ini (LAN /
  Tailscale / Tailscale HTTPS), cookie Secure, password awal, jumlah admin,
  login gagal 24 jam, umur backup.
- Di server: `scripts/security-check.sh` (hanya membaca) memeriksa izin `.env`,
  port yang terbuka di host, respons tanpa login, header keamanan, dan
  Tailscale Funnel. Jalankan setelah instalasi & setiap update.
- Pengujian otomatis: `backend/tests/test_security.py` mengambil daftar endpoint
  langsung dari aplikasi dan memastikan setiap endpoint butuh login, setiap
  perubahan butuh header CSRF, peran viewer tidak bisa mengubah apa pun, dan
  password/URL kamera tidak pernah muncul di respons mana pun. Audit dependensi:
  `pip-audit -r requirements.txt` dan `npm audit` (keduanya bersih per Fase 6).
- Akses jarak jauh: [docs/REMOTE-ACCESS.md](docs/REMOTE-ACCESS.md) (Tailscale).
- Kamera: [docs/CAMERAS.md](docs/CAMERAS.md) — isolasi kamera di VLAN/SSID
  terpisah sangat disarankan.

## iPhone & HP

- Safari → buka dashboard → tombol Bagikan → **Add to Home Screen**. Aplikasi
  terbuka layar penuh tanpa bilah Safari, dengan ikon sendiri.
- Di HP ada **tab bawah** (Beranda, Live, Playback, Event, Menu) agar bisa
  dipakai satu tangan; tata letak mengikuti notch/home indicator iPhone.
- Untuk akses dari luar rumah, ikuti [docs/REMOTE-ACCESS.md](docs/REMOTE-ACCESS.md)
  (Tailscale + HTTPS). HTTPS disarankan agar Add to Home Screen, layar penuh,
  dan cookie `Secure` bekerja penuh.

## Live view

- Pemutar MSE langsung dari go2rtc bawaan Frigate lewat
  `/live/mse/api/ws?src=<nama-stream>`. nginx memeriksa sesi login dan bahwa
  nama stream milik kamera aktif sebelum koneksi diteruskan. Browser hanya
  mengenal nama stream, tidak pernah URL/kredensial kamera.
- Grid memakai **sub stream** (hemat CPU & data); tombol **HD** atau layar
  penuh beralih ke main stream. Tanpa transcoding.
- Stream otomatis diputus saat tile tidak terlihat atau aplikasi di latar
  belakang, dan tersambung ulang otomatis (2→30 detik) bila terputus.
- iPhone: Safari 17.1+ memakai ManagedMediaSource. Browser tanpa MSE
  menampilkan snapshot yang diperbarui tiap 2 detik. Layar penuh di iPhone
  memakai mode layar penuh halaman (Safari tidak mengizinkan fullscreen elemen).

## Menambah kamera (wizard onboarding)

Menu **Camera Management → Tambah kamera**: pilih merek → isi koneksi →
uji kompatibilitas → aktifkan. Endpoint di baliknya:

| Langkah | Endpoint | Peran |
|---|---|---|
| 1. Daftarkan kamera (status `draft`) | `POST /api/cameras` | operator |
| 2. Uji kompatibilitas | `POST /api/cameras/{id}/test` | operator |
| 3. Aktifkan (ditulis ke Frigate) | `POST /api/cameras/{id}/activate` | operator |
| Nonaktifkan / hapus | `POST /api/cameras/{id}/disable`, `DELETE /api/cameras/{id}` | operator |
| Tulis ulang config Frigate | `POST /api/cameras/apply-config` | admin |

- Uji kompatibilitas memeriksa port, ONVIF (mencari URL stream), lalu RTSP
  dengan `ffprobe` (codec, resolusi, fps). Bila kamera menjawab 401, uji
  langsung berhenti agar akun kamera tidak terkunci. Sumber `tapo`/`tuya`
  diuji lewat stream sementara di go2rtc. Detail: [docs/CAMERAS.md](docs/CAMERAS.md).
- Alamat kamera wajib **IP LAN** (bukan nama host / IP publik).
- Mengubah IP/port/path/kredensial mengembalikan kamera ke `draft`: uji &
  aktifkan ulang. Menghapus kamera tidak menghapus rekamannya (dibersihkan
  Frigate sesuai retensi).
- Saat diaktifkan, backend menulis `go2rtc.streams` + `cameras` ke config
  Frigate lewat `POST /api/config/save` (Frigate memvalidasi dulu; bila
  ditolak, aktivasi dibatalkan dan pesan Frigate ditampilkan). Config memuat
  kredensial kamera dalam bentuk URL, karena itu file-nya ber-mode 600 dan
  tidak pernah dikirim ke frontend.
- Status online/offline kamera diperbarui tiap 15 detik dari statistik Frigate.

## Pengembangan lokal

```bash
# Backend (Python 3.12)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
pip-audit -r requirements.txt   # cek kerentanan dependensi

# Frontend (Node 22+)
cd frontend
npm install
npm run dev        # proxy /api ke http://127.0.0.1:8000
# Opsional: FRIGATE_DEV_URL=http://<frigate>:5000 npm run dev
# meneruskan /vod & /live ke Frigate TANPA cek sesi — hanya untuk dev lokal.
npm run build
```

## Struktur

```
backend/        FastAPI: app/{api,core,models,services}, tests/, Dockerfile
frontend/       React + TS + Tailwind: src/{components,pages,hooks,services}, nginx.conf, Dockerfile
frigate/        config.yml awal Frigate (disalin sekali ke APPDATA_DIR)
database/       migrasi SQL (dijalankan otomatis oleh backend)
scripts/        setup, backup, restore, update
docs/           kamera, deteksi AI, akses jarak jauh
docker-compose.yml, docker-compose.igpu.yml, .env.example
```

## Peta jalan

| Fase | Isi | Status |
|---|---|---|
| 1 | Struktur, Docker Compose, Frigate + go2rtc, sistem berjalan | ✅ |
| 2 | FastAPI: auth (login, sesi, RBAC, audit), API kamera, uji kompatibilitas, enkripsi kredensial, generator config Frigate, deteksi offline, backup | ✅ |
| 3 | Dashboard React: grid live 1/2/4, fullscreen, status kamera, monitoring, UI kelola kamera + wizard, UI pengguna & audit | ✅ |
| 4 | Rekaman 24/7, playback (kalender/timeline), retensi 7 hari, manajemen storage | ✅ |
| 5 | Deteksi gerak & AI (OpenVINO), toggle AI, riwayat event & snapshot | ✅ |
| 6 | Polish mobile/iPhone, akses jarak jauh, pengujian keamanan | ✅ |

## Verifikasi di server

Semua fase sudah diuji sejauh mungkin tanpa Docker (pytest, build frontend, uji
browser dengan Frigate tiruan). Hal berikut HANYA bisa dipastikan di server
Linux dengan kamera asli — cek satu per satu setelah instalasi:

1. `docker compose up -d --build` berhasil; semua container `healthy`
   (termasuk frontend dengan filesystem read-only).
2. Frigate 0.18 menerima config yang ditulis aplikasi (log `cctv-frigate`
   tanpa error), termasuk path model OpenVINO.
3. Wizard kamera: Tapo (RTSP `/stream1` & `/stream2`, atau protokol `tapo://`)
   dan Bardi (RTSP bila ada, atau Tuya) lulus uji lalu aktif.
4. Live view MSE berjalan di Chrome dan Safari iPhone (lewat LAN & Tailscale).
5. Rekaman 24/7 muncul di Playback; unduh klip & snapshot berhasil.
6. Deteksi: event orang/kendaraan muncul di Security Events dengan thumbnail.
7. Retensi: setelah 8 hari, rekaman tertua (> 7 hari) terhapus otomatis.
8. `scripts/security-check.sh` tanpa temuan GAGAL.
9. Dari jaringan seluler (Tailscale mati), `http://<IP-publik>:8080` TIDAK
   bisa dibuka.
