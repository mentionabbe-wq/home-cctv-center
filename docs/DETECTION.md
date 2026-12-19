# Deteksi AI (Frigate + OpenVINO, Intel)

Detektor default: **OpenVINO** dengan model SSDLite MobileNet v2 yang sudah
ada di image Frigate. Deteksi berjalan pada **substream** (resolusi rendah,
5 fps) agar ringan; rekaman tetap dari main stream tanpa transcode.

Deteksi per kamera diaktifkan di Fase 5 (toggle AI di aplikasi). Di Fase 1
semua deteksi mati.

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
