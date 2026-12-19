import { useEffect, useRef, useState } from "react";
import { api, type Camera } from "../services/api";
import type { PlayerState } from "../services/mse";
import { relativeTime } from "./format";
import { Icon } from "./Icon";
import { LivePlayer } from "./LivePlayer";

const ICON_EXPAND = "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5";
const ICON_CLOSE = "M6 6l12 12M18 6L6 18";

const CONN: Record<PlayerState, { label: string; dot: string }> = {
  idle: { label: "Jeda", dot: "bg-slate-400" },
  connecting: { label: "Menyambung", dot: "bg-warning animate-pulse" },
  reconnecting: { label: "Menyambung ulang", dot: "bg-warning animate-pulse" },
  live: { label: "Live", dot: "bg-online" },
  unsupported: { label: "Snapshot", dot: "bg-primary" },
};

/** true bila elemen terlihat di layar DAN tab aktif — selain itu stream diputus (hemat). */
function useOnScreen(ref: React.RefObject<HTMLElement | null>): boolean {
  const [visible, setVisible] = useState(false);
  const [pageVisible, setPageVisible] = useState(!document.hidden);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.1 });
    io.observe(el);
    const onVis = () => setPageVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [ref]);
  return visible && pageVisible;
}

export function CameraTile({ camera }: { camera: Camera }) {
  const rootRef = useRef<HTMLDivElement>(null);
  const onScreen = useOnScreen(rootRef);
  const [conn, setConn] = useState<PlayerState>("idle");
  const [hd, setHd] = useState(false);
  const [nativeFs, setNativeFs] = useState(false);
  const [pseudoFs, setPseudoFs] = useState(false);
  const fullscreen = nativeFs || pseudoFs;

  useEffect(() => {
    const onChange = () => setNativeFs(document.fullscreenElement === rootRef.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);

  useEffect(() => {
    if (!pseudoFs) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPseudoFs(false);
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [pseudoFs]);

  async function toggleFullscreen() {
    if (fullscreen) {
      if (document.fullscreenElement) await document.exitFullscreen().catch(() => undefined);
      setPseudoFs(false);
      return;
    }
    const el = rootRef.current;
    // iPhone Safari tidak mendukung fullscreen elemen non-video: pakai layar penuh CSS.
    if (el?.requestFullscreen) {
      try {
        await el.requestFullscreen();
        return;
      } catch {
        /* jatuh ke mode CSS */
      }
    }
    setPseudoFs(true);
  }

  const online = camera.health.online;
  const useMain = fullscreen || hd || !camera.streams.sub;
  const stream = useMain ? camera.streams.main : (camera.streams.sub as string);
  const resolution = useMain ? camera.main_resolution : camera.sub_resolution;
  const recording = camera.record_enabled && online === true;

  return (
    <div
      ref={rootRef}
      className={`group relative overflow-hidden bg-black ${
        pseudoFs
          ? "fixed inset-0 z-50 pb-[env(safe-area-inset-bottom)] pt-[env(safe-area-inset-top)]"
          : "aspect-video rounded-xl border border-line"
      }`}
    >
      <LivePlayer
        stream={stream}
        snapshotUrl={api.snapshotUrl(camera.id, useMain ? 720 : 360)}
        active={onScreen || fullscreen}
        onState={(s) => setConn(s)}
      />

      {online === false && conn !== "live" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-navy-950/80 text-center">
          <span className="text-sm font-semibold text-offline">Kamera offline</span>
          <span className="mt-1 text-xs text-muted">
            {camera.health.detail ?? "Tidak ada gambar"} ·{" "}
            {camera.health.last_online_at ? `terakhir aktif ${relativeTime(camera.health.last_online_at)}` : "belum pernah online"}
          </span>
        </div>
      )}

      {/* Atas: nama, status, REC */}
      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-2 bg-gradient-to-b from-black/70 to-transparent p-2.5 pt-[max(0.625rem,env(safe-area-inset-top))]">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-white drop-shadow">{camera.name}</div>
          <div className="mt-0.5 flex items-center gap-1.5 text-[11px]">
            <span className={`h-2 w-2 rounded-full ${online ? "bg-online" : online === false ? "bg-offline" : "bg-slate-400"}`} />
            <span className={online ? "text-online" : online === false ? "text-offline" : "text-slate-300"}>
              {online ? "Online" : online === false ? "Offline" : "Memeriksa"}
            </span>
          </div>
        </div>
        {camera.record_enabled && (
          <span
            className={`flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wide ${
              recording ? "bg-offline/90 text-white" : "bg-slate-700/80 text-slate-300"
            }`}
            title={recording ? "Merekam 24/7" : "Rekaman tertunda (kamera offline)"}
          >
            <span className={`h-1.5 w-1.5 rounded-full bg-white ${recording ? "animate-pulse" : ""}`} />
            REC
          </span>
        )}
      </div>

      {/* Bawah: koneksi, resolusi, terakhir aktif, tombol */}
      <div className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-2 bg-gradient-to-t from-black/75 to-transparent p-2.5">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-slate-200">
          <span className="flex items-center gap-1" title="Koneksi stream">
            <span className={`h-1.5 w-1.5 rounded-full ${CONN[conn].dot}`} />
            {CONN[conn].label}
          </span>
          {resolution && <span>{resolution}</span>}
          {camera.health.fps != null && camera.health.fps > 0 && <span>{Math.round(camera.health.fps)} fps</span>}
          {camera.health.last_online_at && (
            <span className="hidden sm:inline">aktif {relativeTime(camera.health.last_online_at)}</span>
          )}
        </div>
        <div className="flex shrink-0 gap-1">
          {camera.streams.sub && !fullscreen && (
            <button
              onClick={() => setHd((v) => !v)}
              className={`rounded px-1.5 py-1 text-[10px] font-bold ${hd ? "bg-primary text-white" : "bg-black/50 text-slate-200"}`}
              title="Kualitas tinggi (main stream)"
              aria-pressed={hd}
            >
              HD
            </button>
          )}
          <button
            onClick={() => void toggleFullscreen()}
            className="rounded bg-black/50 p-1.5 text-white hover:bg-black/70"
            aria-label={fullscreen ? "Keluar layar penuh" : "Layar penuh"}
          >
            <Icon path={fullscreen ? ICON_CLOSE : ICON_EXPAND} className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
