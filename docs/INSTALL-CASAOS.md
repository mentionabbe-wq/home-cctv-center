# Instalasi di CasaOS — langkah demi langkah (cara manual)

> **Lebih mudah:** impor satu file yml di CasaOS tanpa upload kode —
> lihat [CASAOS-IMPORT.md](CASAOS-IMPORT.md). Panduan di bawah ini adalah cara
> manual (kode di server, build sendiri, `.env`).

Alur lengkap dari laptop Windows sampai CCTV bisa dibuka di iPhone dari luar
rumah. Kerjakan berurutan; setiap tahap punya tanda **✔ Berhasil bila…**.
Jangan lanjut sebelum tanda itu terpenuhi.

Perkiraan waktu: 1–2 jam (paling lama menunggu download image Frigate dan
menyiapkan kamera).

---

## Tahap 0 — Persiapan (di router & aplikasi kamera)

1. **IP tetap.** Di halaman admin router, buat *DHCP reservation* untuk:
   server CasaOS dan keempat kamera. Catat semuanya, misalnya:

   | Perangkat | IP |
   |---|---|
   | Server CasaOS | 192.168.1.10 |
   | Tapo 1 / Tapo 2 | 192.168.1.21 / .22 |
   | Bardi 1 / Bardi 2 | 192.168.1.31 / .32 |

2. **Kamera Tapo:** aplikasi Tapo → pilih kamera → ⚙ → *Advanced Settings* →
   *Camera Account* → buat username & password (BUKAN akun TP-Link Anda).
   Lakukan untuk kedua Tapo. Catat.
3. **Kamera Bardi:** cek di aplikasi Bardi/Smart Life apakah ada menu
   RTSP/ONVIF. Bila tidak ada, baca [CAMERAS.md](CAMERAS.md) bagian Bardi
   (pilihan Tuya beserta batasannya) — bisa dikerjakan belakangan.
4. **HDD rekaman** sudah terpasang di server (disk terpisah dari disk sistem).
5. **Router:** pastikan TIDAK ada port-forward ke server dan matikan UPnP.

✔ Berhasil bila: IP semua perangkat sudah tetap dan akun kamera Tapo sudah dibuat.

---

## Tahap 1 — Bungkus kode di laptop

Buka PowerShell di laptop:

```powershell
$desk = [Environment]::GetFolderPath("Desktop")
git -C "<folder-proyek-home-cctv-center>" archive --format=tar.gz --prefix=home-cctv-center/ -o "$desk\home-cctv-center.tar.gz" HEAD
explorer.exe /select,"$desk\home-cctv-center.tar.gz"
```

✔ Berhasil bila: Explorer terbuka dengan `home-cctv-center.tar.gz` (±160 KB)
terpilih di Desktop (bila Desktop disinkronkan OneDrive, letaknya di dalam
folder OneDrive).

---

## Tahap 2 — Kirim ke server & masuk lewat SSH

Ganti `192.168.1.10` dengan IP server dan `casaos` dengan username Linux
server (yang dipakai saat memasang CasaOS):

```powershell
scp "$([Environment]::GetFolderPath('Desktop'))\home-cctv-center.tar.gz" casaos@192.168.1.10:~/
ssh casaos@192.168.1.10
```

Semua perintah tahap berikutnya dijalankan **di dalam SSH** (server).

Lalu pasang kodenya di `/opt`:

```bash
sudo tar xzf ~/home-cctv-center.tar.gz -C /opt
cd /opt/home-cctv-center
docker compose version
```

✔ Berhasil bila: `docker compose version` menampilkan versi (v2.x). CasaOS
sudah menyertakan Docker; bila perintah ini gagal, laporkan pesannya.

> Folder kode (`/opt/home-cctv-center`) TERPISAH dari folder data
> (`/DATA/AppData/home-cctv-center`) dan rekaman (HDD). Mengganti/menimpa kode
> saat update tidak menyentuh data kamera maupun rekaman.

---

### Alternatif: upload lewat Files CasaOS (tanpa scp)

1. Browser → dashboard CasaOS → **Files** → `DATA` → `Downloads` → **Upload**
   → pilih `home-cctv-center.tar.gz` dari Desktop. Jangan diekstrak di Files.
2. Buka terminal (SSH, atau terminal web CasaOS bila versi Anda punya), lalu:

   ```bash
   sudo tar xzf /DATA/Downloads/home-cctv-center.tar.gz -C /opt
   cd /opt/home-cctv-center
   docker compose version
   ```

Selalu upload file **.tar.gz**, jangan folder proyek dari OneDrive: folder itu
berisi ±330 MB file pengembangan dan upload lewat browser bisa merusak izin
eksekusi skrip `.sh`.

---

## Tahap 3 — Siapkan HDD rekaman

Lihat disk yang ada:

```bash
lsblk -f
```

Cari HDD (biasanya `sdb`, ukurannya sesuai HDD Anda) dan lihat kolom
**MOUNTPOINTS**:

**A. HDD sudah ter-mount** (mis. CasaOS sudah memasangnya di `/media/...` atau
`/DATA/...`) dan formatnya `ext4` → catat mount point itu, misalnya
`/media/HDD`. Lanjut ke Tahap 4.

**B. HDD belum ter-mount tapi sudah ext4** (ada `ext4` di kolom FSTYPE):

```bash
sudo mkdir -p /mnt/hdd
sudo blkid /dev/sdb1                   # salin nilai UUID="..."
echo 'UUID=ISI-UUID-DI-SINI /mnt/hdd ext4 defaults,nofail,noatime 0 2' | sudo tee -a /etc/fstab
sudo mount -a
df -h /mnt/hdd
```

Mount point = `/mnt/hdd`.

**C. HDD baru/kosong atau formatnya NTFS/exFAT:** format ke ext4 lewat CasaOS
(*Storage* → pilih disk → *Format*), atau minta bantuan dulu. **Memformat
menghapus seluruh isi HDD** — pastikan disk yang benar dan tidak berisi data
penting.

✔ Berhasil bila: `df -h <mount point>` menunjukkan ukuran HDD (bukan ukuran SSD sistem).

---

## Tahap 4 — Konfigurasi (`.env`)

```bash
cd /opt/home-cctv-center
sudo scripts/setup.sh
```

Skrip ini membuat `.env` berisi kunci rahasia acak dan **menampilkan password
admin awal satu kali** — catat sekarang.

Lalu arahkan folder rekaman ke HDD:

```bash
sudo nano .env
```

Ubah baris ini (ganti dengan mount point dari Tahap 3, tambahkan `/cctv`):

```
RECORDINGS_DIR=/media/HDD/cctv
```

Biarkan `APPDATA_DIR=/DATA/AppData/home-cctv-center` (konvensi CasaOS, di SSD).
Simpan: `Ctrl+O`, Enter, `Ctrl+X`. Jalankan ulang pemeriksaan (aman, `.env`
tidak ditimpa):

```bash
sudo scripts/setup.sh
```

**Simpan cadangan `CREDENTIAL_KEY`** ke password manager:

```bash
sudo grep CREDENTIAL_KEY .env
```

Tanpa kunci ini, password kamera di database tidak bisa dibaca bila server
harus dipasang ulang.

✔ Berhasil bila: setup menampilkan **"Rekaman di disk terpisah"** beserta
ukuran HDD, dan "docker-compose.yml valid". Bila muncul peringatan "disk yang
SAMA", `RECORDINGS_DIR` belum menunjuk ke HDD — perbaiki dulu.

---

## Tahap 5 — Jalankan

```bash
sudo docker compose up -d --build
```

Pertama kali butuh 5–20 menit (download Frigate ±1–2 GB dan build aplikasi).
Lalu pantau:

```bash
sudo docker compose ps
```

Ulangi tiap menit sampai **frigate, backend, frontend** berstatus
`healthy` (Frigate bisa sampai 3 menit). `cctv-frigate-init` berstatus
`exited (0)` — itu normal.

✔ Berhasil bila: ketiga container `healthy`.

Bila ada yang `unhealthy`/restart terus, ambil lognya dan kirimkan:

```bash
sudo docker logs cctv-frigate --tail 100
sudo docker logs cctv-backend --tail 100
sudo docker logs cctv-frontend --tail 50
```

> Container ini akan tampil di dashboard CasaOS. Kelola HANYA lewat perintah
> di panduan ini. Jangan klik *Uninstall*, *Update*, atau ubah setelan
> container dari UI CasaOS — perubahan di sana bisa bertabrakan dengan
> `docker-compose.yml`.

---

## Tahap 6 — Login pertama

1. Dari laptop/HP di jaringan rumah buka `http://192.168.1.10:8080`.
2. Login `admin` + password dari Tahap 4 → wajib ganti password (min. 10
   karakter).
3. Buka **System Monitoring**: Database, Frigate, Penyimpanan rekaman harus OK
   dan kapasitas yang tampil = ukuran HDD.
4. Hapus password awal dari `.env` (sudah tidak dipakai):

   ```bash
   sudo sed -i 's/^ADMIN_PASSWORD=.*/ADMIN_PASSWORD=/' /opt/home-cctv-center/.env
   ```

✔ Berhasil bila: dashboard terbuka dan System Monitoring semua OK.

---

## Tahap 7 — Tambah kamera (satu per satu)

**Camera Management → + Tambah kamera**. Wizard punya 4 langkah: Merek →
Koneksi → Uji kompatibilitas → Aktifkan. Mulai dari Tapo:

| Isian | Tapo |
|---|---|
| Merek | TP-Link → **Lanjut** |
| Metode | RTSP langsung |
| Nama kamera | mis. Teras Depan |
| Alamat IP kamera | 192.168.1.21 |
| Username / password | *Camera Account* dari Tahap 0 |
| Path main / sub stream | `/stream1` / `/stream2` |

Tekan **Simpan & uji**. Bila lulus (resolusi & codec tampil), tekan
**Aktifkan kamera**. Ulangi untuk Tapo kedua (**Tambah kamera lain**). Bila
gagal, baca pesan di laporan uji; coba metode ONVIF (port 2020) lewat
**Ubah detail** → **Uji ulang**.

**Bardi:** coba RTSP/ONVIF dulu bila aplikasinya menyediakan. Bila tidak ada,
ikuti pilihan Tuya di [CAMERAS.md](CAMERAS.md) — tetap diuji di wizard sebelum
aktif; kamera yang gagal uji tidak akan pernah diaktifkan.

Setelah kamera aktif:
- **Live Camera** → gambar muncul dalam beberapa detik.
- Tunggu ±5 menit → **Recordings** menunjukkan "Merekam".
- Opsional: **Ubah → Deteksi AI** aktif, pilih Orang/Kendaraan/Hewan.

✔ Berhasil bila: kamera tampil live dan status rekaman "Merekam".

---

## Tahap 8 — Backup pertama

**Settings → Backup konfigurasi → Buat backup sekarang → Unduh**, simpan di
laptop/cloud. Backup otomatis berjalan tiap hari jam 03:00 setelahnya.

---

## Tahap 9 — Akses dari luar rumah (Tailscale)

Di server (SSH):

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up            # buka link yang muncul, login akun Tailscale
```

Di [admin console Tailscale](https://login.tailscale.com/admin/dns) aktifkan
**MagicDNS** dan **HTTPS Certificates**, lalu di server:

```bash
sudo tailscale serve --bg 8080
tailscale serve status       # catat alamat https://<nama>.<tailnet>.ts.net
```

Aktifkan cookie aman:

```bash
cd /opt/home-cctv-center
sudo sed -i 's/^COOKIE_SECURE=.*/COOKIE_SECURE=true/' .env
sudo docker compose up -d
```

> Setelah `COOKIE_SECURE=true`, login hanya bisa lewat alamat `https://…ts.net`
> (juga dari rumah, selama Tailscale aktif di perangkat). Alamat
> `http://192.168.1.10:8080` tidak bisa dipakai login lagi.

**Jangan** aktifkan *Funnel* di Tailscale (itu membuka layanan ke internet publik).

✔ Berhasil bila: dengan Tailscale aktif, `https://<nama>.<tailnet>.ts.net`
terbuka dan bisa login; **Settings → Pemeriksaan keamanan** menunjukkan akses
"Tailscale + HTTPS".

---

## Tahap 10 — Pasang di iPhone

1. App Store → **Tailscale** → login akun yang sama → aktifkan.
2. Safari → `https://<nama>.<tailnet>.ts.net` → login.
3. Tombol Bagikan → **Add to Home Screen** → Tambah.
4. Buka ikon **CCTV** dari Home Screen.

✔ Berhasil bila: dengan Wi-Fi dimatikan (pakai data seluler) dan Tailscale
aktif, live view tetap jalan.

---

## Tahap 11 — Pemeriksaan keamanan akhir

```bash
cd /opt/home-cctv-center
sudo scripts/security-check.sh
```

Lalu uji dari luar: di HP matikan Wi-Fi **dan** Tailscale, buka
`http://<IP-publik-rumah>:8080` (IP publik terlihat di halaman admin router).

✔ Berhasil bila: security-check tanpa **GAGAL**, dan dari luar tanpa Tailscale
halaman TIDAK bisa dibuka.

---

## Setelah terpasang

| Keperluan | Perintah (di `/opt/home-cctv-center`) |
|---|---|
| Status container | `sudo docker compose ps` |
| Log | `sudo docker logs cctv-frigate --tail 100` |
| Restart semua | `sudo docker compose restart` |
| Backup manual | `sudo scripts/backup.sh` |
| Cek keamanan | `sudo scripts/security-check.sh` |

**Update aplikasi** (kode baru dari laptop):

```bash
# di laptop: ulangi Tahap 1 & scp seperti Tahap 2, lalu di server:
sudo tar xzf ~/home-cctv-center.tar.gz -C /opt
cd /opt/home-cctv-center
sudo scripts/update.sh
```

`update.sh` membuat backup dulu, lalu membangun ulang. `.env`, data kamera, dan
rekaman tidak tersentuh (`.env` tidak ada di arsip, jadi tidak tertimpa).

**Jangan pernah:**
- `docker compose down -v` atau menghapus `/DATA/AppData/home-cctv-center`;
- menghapus/memformat HDD rekaman tanpa sengaja;
- port-forward 8080/8971/554 di router;
- menghapus container lewat UI CasaOS.

## Masalah umum

| Gejala | Penyebab & solusi |
|---|---|
| Halaman `:8080` tidak terbuka | `sudo docker compose ps` → frontend belum healthy; cek `docker logs cctv-frontend` |
| System Monitoring: kapasitas = ukuran SSD | `RECORDINGS_DIR` bukan di HDD atau HDD tidak ter-mount (Tahap 3–4), lalu `sudo docker compose up -d` |
| Uji kamera "tidak terjangkau" | IP salah / kamera beda jaringan; `ping 192.168.1.21` dari server |
| Uji kamera "autentikasi gagal" | Pakai *Camera Account* Tapo, bukan akun TP-Link |
| Live hitam, status online | Cek codec di laporan uji; H.265 tidak tampil di sebagian browser — pakai stream H.264 bila kamera menyediakan |
| Tidak bisa login setelah Tahap 9 | Pakai alamat `https://…ts.net`, bukan `http://IP:8080` |
| Lupa password admin | Admin lain bisa reset di Settings; bila satu-satunya admin, minta bantuan (perlu akses server) |
