import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Mode dev: `npm run dev` lalu backend di http://127.0.0.1:8000.
// Produksi: berkas statis disajikan nginx (lihat nginx.conf).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: false, ws: true },
    },
  },
  build: {
    sourcemap: false,
    target: "es2020",
  },
});
