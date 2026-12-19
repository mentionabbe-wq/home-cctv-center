export interface NavItem {
  to: string;
  label: string;
  icon: string; // path SVG 24x24 (stroke)
  /** Fase pembangunan tempat halaman ini selesai. */
  phase: number;
  description: string;
}

export const NAV_ITEMS: NavItem[] = [
  {
    to: "/",
    label: "Dashboard",
    icon: "M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z",
    phase: 3,
    description: "Grid live 2x2, ringkasan kamera online/offline, status rekaman & storage.",
  },
  {
    to: "/live",
    label: "Live Camera",
    icon: "M15 10l5-3v10l-5-3M3 6h12v12H3z",
    phase: 3,
    description: "Tampilan live 1/2/4 kamera dan layar penuh, via substream go2rtc.",
  },
  {
    to: "/playback",
    label: "Playback",
    icon: "M5 3l14 9-14 9z",
    phase: 4,
    description: "Kalender, timeline, pilih kamera & jam, putar/jeda, maju/mundur cepat, unduh, snapshot.",
  },
  {
    to: "/recordings",
    label: "Recordings",
    icon: "M12 8v4l3 2M12 3a9 9 0 100 18 9 9 0 000-18z",
    phase: 4,
    description: "Status rekaman 24/7 per kamera dan pencarian rekaman per tanggal/kamera/jam.",
  },
  {
    to: "/events",
    label: "Security Events",
    icon: "M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7z",
    phase: 5,
    description: "Riwayat deteksi gerak, orang, kendaraan, hewan beserta snapshot.",
  },
  {
    to: "/cameras",
    label: "Camera Management",
    icon: "M4 7h3l2-3h6l2 3h3v13H4zM12 10a3.5 3.5 0 100 7 3.5 3.5 0 000-7z",
    phase: 3,
    description: "Tambah/ubah/hapus kamera, wizard onboarding dan uji kompatibilitas RTSP/ONVIF.",
  },
  {
    to: "/storage",
    label: "Storage Management",
    icon: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3",
    phase: 4,
    description: "Kapasitas HDD, perkiraan sisa hari, status retensi 7 hari, peringatan hampir penuh.",
  },
  {
    to: "/system",
    label: "System Monitoring",
    icon: "M3 12h4l3-8 4 16 3-8h4",
    phase: 3,
    description: "Status database, Frigate, HDD, FPS tiap kamera, kecepatan detektor.",
  },
  {
    to: "/settings",
    label: "Settings",
    icon: "M12 9a3 3 0 100 6 3 3 0 000-6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z",
    phase: 3,
    description: "Akun & peran pengguna, ganti password, audit log, backup konfigurasi.",
  },
];
