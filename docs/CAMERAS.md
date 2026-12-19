# Kompatibilitas kamera: Bardi & TP-Link

Model keempat kamera belum diketahui, jadi aplikasi **tidak berasumsi** kamera
mendukung RTSP atau ONVIF. Setiap kamera masuk lewat wizard onboarding (Fase 2):

1. Isi satu kamera: nama, merek, IP, username/password (password langsung
   dienkripsi di backend).
2. **Uji kompatibilitas** — backend mencoba berurutan:
   - port terbuka: 554 (RTSP), 2020/80/8000 (ONVIF), 443/8800 (Tapo);
   - ONVIF `GetProfiles` → `GetStreamUri` (menemukan URL main & sub stream);
   - RTSP path umum per merek (lihat tabel) dengan `ffprobe`, mencatat codec,
     resolusi dan fps tiap stream;
   - jalur alternatif (go2rtc `tapo://`) bila RTSP/ONVIF tidak ada.
3. Hasil uji ditampilkan (tanpa kredensial). Kamera baru bisa **diaktifkan**
   setelah lulus. Saat diaktifkan, backend menulis stream go2rtc + kamera ke
   config Frigate lalu me-restart Frigate.

## Langkah pertama: identifikasi model

Lihat stiker di bawah/belakang kamera atau di aplikasi (Tapo: *Device Info*;
Bardi: *Device* → ikon pensil → *Device Information*). Catat model & firmware
untuk tiap kamera — ini menentukan jalur di bawah.

Berikan **IP tetap** ke tiap kamera (DHCP reservation di router). IP yang
berubah = kamera "offline" di NVR.

## TP-Link (Tapo / VIGI)

Kebanyakan kamera Tapo (C100/C200/C210/C310/C320WS/C500/C510W, dll.)
mendukung RTSP + ONVIF lokal **setelah membuat "Camera Account"**:

Aplikasi Tapo → pilih kamera → ⚙ → *Advanced Settings* → *Camera Account* →
buat username & password (BUKAN akun cloud TP-Link).

| Stream | URL |
|---|---|
| Main (rekaman) | `rtsp://USER:PASS@IP:554/stream1` |
| Sub (live & deteksi) | `rtsp://USER:PASS@IP:554/stream2` |
| ONVIF | port `2020` |

Bila model/firmware Anda tidak punya RTSP (beberapa model baterai seperti
C400/C420 dan seri lama tertentu): go2rtc punya sumber native
`tapo://CLOUD_PASSWORD@IP` (protokol lokal Tapo, tetap di LAN). Catatan jujur:
ini dukungan komunitas, bisa rusak setelah update firmware, dan memakai
password akun cloud TP-Link. Kamera baterai umumnya tidak cocok untuk 24/7.

Kamera seri **VIGI** mendukung RTSP/ONVIF standar.

## Bardi (berbasis Tuya)

Bardi adalah produk white-label platform **Tuya/Smart Life**. Kebanyakan
kamera Bardi **tidak** menyediakan RTSP atau ONVIF di firmware bawaannya.
Pilihan, dari yang paling disarankan:

1. **Cek dulu RTSP/ONVIF bawaan.** Sebagian kecil kamera Tuya punya opsi ONVIF
   di aplikasi (*Settings* → *ONVIF*), atau port 554/8554 terbuka. Wizard akan
   memeriksa ini otomatis. Bila ada → pakai seperti kamera RTSP biasa.
2. **go2rtc `tuya://` (cloud).** go2rtc dapat mengambil stream lewat API cloud
   Tuya (akun Smart Life atau Tuya IoT Developer: `device_id`, `uid`,
   `client_id`, `client_secret`). Keterbatasan yang perlu diterima:
   - video lewat **internet & server Tuya**, bukan lokal → bila internet mati,
     rekaman berhenti; latensi lebih tinggi; privasi bergantung pada cloud;
   - akun developer Tuya gratis perlu diperpanjang berkala, dan API cloud bisa
     berubah/dibatasi kapan saja;
   - kualitas/kestabilan tergantung model.
   Cocok sebagai jembatan sementara, bukan untuk kamera keamanan utama.
3. **Firmware alternatif** (mis. OpenIPC/thingino) untuk chip tertentu:
   memberi RTSP lokal penuh, tetapi berisiko *brick*, menghapus garansi, dan
   hanya untuk chip yang didukung. Tidak diotomatisasi oleh aplikasi ini.
4. **Ganti kamera** dengan yang mendukung RTSP/ONVIF lokal (mis. Tapo C200/C210,
   Tapo C310/C320WS untuk luar ruang, atau seri VIGI). Untuk NVR 24/7 ini
   pilihan paling stabil dan aman.

## Catatan WiFi

- Kamera WiFi sering putus sesaat. Frigate/go2rtc otomatis menyambung ulang;
  aplikasi menandai kamera offline bila tidak ada frame > 30 detik.
- Kekuatan sinyal di bawah -70 dBm biasanya menyebabkan gambar patah-patah.
  Pertimbangkan access point/mesh dekat kamera.
- Jangan buka akses kamera ke internet. Idealnya taruh kamera di VLAN/SSID
  terpisah yang hanya bisa diakses server NVR.
