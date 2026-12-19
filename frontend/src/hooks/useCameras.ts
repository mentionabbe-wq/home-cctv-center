import { api } from "../services/api";
import { usePolling } from "./usePolling";

/** Daftar kamera + status kesehatan, diperbarui tiap 10 detik. */
export function useCameras() {
  return usePolling(api.cameras, 10_000);
}
