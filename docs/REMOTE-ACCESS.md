# Akses jarak jauh (Tailscale saja)

Aturan:

- **Jangan** port-forward 8080, 8971, 554/8554 atau 1984 di router.
- **Jangan** memakai DDNS/UPnP untuk membuka dashboard atau RTSP ke internet.
- Akses dari luar rumah hanya lewat **Tailscale** (WireGuard terenkripsi,
  hanya perangkat di tailnet Anda yang bisa masuk), dan tetap harus login ke
  aplikasi.

## 1. Pasang Tailscale di server

CasaOS: App Store → Tailscale, atau langsung di host:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
tailscale ip -4      # catat IP 100.x.y.z
```

(Di Proxmox, pasang di VM/LXC yang menjalankan Docker.)

## 2. Pasang Tailscale di iPhone

App Store → Tailscale → login akun yang sama → aktifkan VPN.
Buka `http://100.x.y.z:8080` di Safari.

## 3. (Disarankan) HTTPS dengan `tailscale serve`

HTTPS diperlukan agar cookie sesi bisa diberi flag `Secure` dan agar fitur
browser tertentu (layar penuh, PWA) berjalan mulus di iPhone.

```bash
# Aktifkan MagicDNS + HTTPS Certificates di admin console Tailscale dulu.
sudo tailscale serve --bg 8080
tailscale serve status    # https://<nama-server>.<tailnet>.ts.net
```

Lalu di `.env`:

```
COOKIE_SECURE=true
```

dan `docker compose up -d`. Opsional: batasi dashboard hanya untuk Tailscale +
localhost dengan `APP_BIND=127.0.0.1` (tailscale serve meneruskan dari
localhost). Akses LAN langsung lalu tidak tersedia — pilih sesuai kebutuhan.

## 4. ACL Tailscale

Di admin console, batasi siapa yang boleh mengakses server NVR (mis. hanya
perangkat anggota keluarga). Jangan aktifkan *Funnel* — Funnel membuka layanan
ke internet publik.
