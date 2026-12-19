import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Mode dev: `npm run dev` lalu backend di http://127.0.0.1:8000.
// /vod & /live diteruskan langsung ke Frigate (FRIGATE_DEV_URL) TANPA pemeriksaan
// sesi — hanya untuk pengembangan lokal. Produksi dijaga nginx (auth_request).
declare const process: { env: Record<string, string | undefined> };
const frigateDev = process.env.FRIGATE_DEV_URL ?? "http://127.0.0.1:5000";
// Produksi: berkas statis disajikan nginx (lihat nginx.conf).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false, ws: true },
      "/vod": { target: frigateDev, changeOrigin: false },
      "/live": { target: frigateDev, changeOrigin: false, ws: true },
    },
  },
  build: {
    sourcemap: false,
    target: "es2020",
  },
});
