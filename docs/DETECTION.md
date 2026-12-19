# Deteksi AI (Frigate + OpenVINO, Intel)

Detektor default: **OpenVINO** dengan model SSDLite MobileNet v2 yang sudah
ada di image Frigate. Deteksi berjalan pada **substream** (resolusi rendah,
5 fps) agar ringan; rekaman tetap dari main stream tanpa transcode.

## Mengaktifkan per kamera

Di aplikasi: **Camera Management → kamera → Ubah → Deteksi AI**, lalu pilih
kategori objek. Backend menulis ke config Frigate:

| Kategori | `objects.track` |
|---|---|
| Orang | `person` |
| Kendaraan | `car`, `motorcycle`, `bicycle`, `bus`, `truck` |
| Hewan | `cat`, `dog`, `bird` |

Kamera baru default **mati** (hemat CPU); saat diaktifkan, kategori default
Orang + Kendaraan. Snapshot event ikut aktif hanya bila deteksi aktif.

## Gerakan vs event objek

- **Gerakan** dideteksi Frigate di semua kamera (analisis piksel murah, tanpa
  AI). Aplikasi menampilkannya sebagai *periode gerakan* dari tanda `motion`
  pada segmen rekaman (tab **Gerakan** di Security Events).
- **Event objek** hanya dibuat bila model AI mengenali objek dari kategori yang
  dipilih, dan hanya untuk kamera dengan Deteksi AI aktif. Inilah daftar utama
  Security Events, lengkap dengan thumbnail dan snapshot.
- Event, snapshot, dan klip event disimpan **7 hari**, mengikuti retensi.

## Beban CPU

Per kamera: deteksi 5 fps pada sub stream (mis. 640×360). Model hanya
dijalankan di area yang bergerak, jadi pemandangan diam hampir tanpa beban.
Perkiraan kasar untuk 4 kamera di CPU Intel modern: satu inti terpakai
sebagian saat ramai. Pantau *Inference speed* dan CPU di System Monitoring;
bila tinggi, matikan deteksi pada kamera yang kurang penting atau pakai iGPU.

## Mengurangi deteksi palsu

- Pilih kategori seperlunya (mis. matikan Hewan bila kucing sering lewat).
- Zona & mask (area yang diabaikan, mis. jalan umum, pohon bergoyang) diatur
  di UI Frigate (port 8971, hanya dari server/Tailscale) → Settings →
  Masks/Zones. Saat pengaturan kamera disimpan di aplikasi, backend
  **mempertahankan** `zones`, `motion` (termasuk mask), `review`, serta
  `objects.mask`/`objects.filters` yang sudah ada di config.
- Naikkan `objects.filters.<label>.min_score`/`threshold` di UI Frigate bila
  masih banyak event palsu.

## CPU vs iGPU

| Kondisi | Setelan |
|---|---|
| VM Proxmox tanpa passthrough iGPU | `detectors.ov.device: CPU` (default) |
| Host/VM/LXC dengan `/dev/dri/renderD128` | `device: GPU` + `docker-compose.igpu.yml` |

Mengaktifkan iGPU:

```bash
ls -l /dev/dri                       # harus ada renderD128
getent group render | cut -d: -f3    # isi RENDER_GID di .env
docker compose -f docker-compose.yml -f docker-compose.igpu.yml up -d
```

Lalu di `${APPDATA_DIR}/frigate/config.yml` ubah `device: CPU` → `device: GPU`
dan restart Frigate (`docker compose restart frigate`). Dengan iGPU, Frigate
juga memakai VAAPI/QSV untuk decode (`hwaccel_args` default `auto`).

**Proxmox:** untuk iGPU di VM perlu PCI passthrough (atau GVT-g/SR-IOV untuk
CPU yang mendukung). Alternatif lebih mudah: jalankan Docker di **LXC** dan
bind `/dev/dri` ke container LXC.

## Pemecahan masalah

- Frigate gagal start dengan error model/OpenVINO: cek log
  `docker logs cctv-frigate`. Sebagai jalan darurat ganti detektor ke
  `type: cpu` (tanpa blok `model:`), lalu laporkan versi Frigate yang dipakai.
- Inference speed terlihat di Frigate UI → *System metrics*. Di CPU modern,
  SSDLite ±10–20 ms; di iGPU ±5–10 ms.
- Model yang lebih akurat (YOLOv9 / YOLO-NAS) bisa dipakai di OpenVINO, tetapi
  harus diekspor dulu sesuai dokumentasi Frigate; tidak diaktifkan default
  agar instalasi tetap sederhana.
