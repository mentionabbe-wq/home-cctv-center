import Hls from "hls.js/light"; // tanpa subtitle/DRM: cukup untuk rekaman CCTV
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { Timeline } from "../components/Timeline";
import { Alert, Button, inputClass } from "../components/ui";
import { useCameras } from "../hooks/useCameras";
import { api, type Segment } from "../services/api";
import { buildPieces, clock, localDayStart, toDayString, videoAt, wallAt, type Piece } from "../services/vodmap";

const WINDOW = 3600; // satu playlist HLS = maks 1 jam rekaman
const SPEEDS = [0.5, 1, 2, 4, 8];
const CLIP_MINUTES = [1, 5, 10, 30];

interface Win {
  start: number;
  end: number;
  pieces: Piece[];
}

export function PlaybackPage() {
  const [params, setParams] = useSearchParams();
  const cams = useCameras();
  const cameras = useMemo(
    () => (cams.data ?? []).filter((c) => c.status === "active" || c.status === "disabled"),
    [cams.data],
  );

  const initialT = Number(params.get("t")) || null;
  const [cameraId, setCameraId] = useState<number | null>(Number(params.get("camera")) || null);
  const [day, setDay] = useState(() => toDayString(initialT ?? Date.now() / 1000));
  const [segments, setSegments] = useState<Segment[] | null>(null);
  const [days, setDays] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [win, setWin] = useState<Win | null>(null);
  const [wall, setWall] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [clipMin, setClipMin] = useState(5);
  const [loadingVideo, setLoadingVideo] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const hlsRef = useRef<Hls | null>(null);
  const winRef = useRef<Win | null>(null);
  const pendingSeek = useRef<number | null>(initialT);
  /** Posisi video yang diminta sebelum metadata siap (diterapkan saat loadedmetadata). */
  const pendingPos = useRef<number | null>(null);
  winRef.current = win;

  const camera = cameras.find((c) => c.id === cameraId) ?? null;
  const dayStart = localDayStart(day);
  const dayEnd = dayStart + 86400;
  const hourStart = wall != null ? Math.floor((wall - dayStart) / 3600) * 3600 + dayStart : dayStart;

  // Kamera default = yang pertama.
  useEffect(() => {
    if (cameraId == null && cameras.length) setCameraId(cameras[0].id);
  }, [cameras, cameraId]);

  // Sinkronkan URL (bisa dibagikan/di-bookmark di jaringan rumah).
  useEffect(() => {
    if (cameraId == null) return;
    const next = new URLSearchParams();
    next.set("camera", String(cameraId));
    if (wall) next.set("t", String(Math.floor(wall)));
    setParams(next, { replace: true });
  }, [cameraId, Math.floor((wall ?? 0) / 30), setParams]); // eslint-disable-line react-hooks/exhaustive-deps

  // Segmen satu hari + daftar hari yang punya rekaman.
  useEffect(() => {
    if (cameraId == null) return;
    setSegments(null);
    setError(null);
    api.segments(cameraId, dayStart, dayEnd).then(setSegments).catch((e: Error) => {
      setSegments([]);
      setError(e.message);
    });
  }, [cameraId, dayStart, dayEnd]);

  useEffect(() => {
    if (cameraId == null) return;
    api.recordingDays(cameraId).then(setDays).catch(() => setDays([]));
  }, [cameraId]);

  const destroyPlayer = useCallback(() => {
    hlsRef.current?.destroy();
    hlsRef.current = null;
    const v = videoRef.current;
    if (v) {
      v.pause();
      v.removeAttribute("src");
      v.load();
    }
  }, []);

  useEffect(() => destroyPlayer, [destroyPlayer]);

  /** Buka playlist mulai `t` (maks 1 jam, tidak melewati akhir hari). */
  const openAt = useCallback(
    (t: number, autoplay = true) => {
      if (!camera || !segments) return;
      const next = segments.find((s) => s.end > t);
      if (!next) {
        setError("Tidak ada rekaman setelah waktu ini pada tanggal tersebut.");
        return;
      }
      setError(null);
      const start = Math.max(t, next.start);
      const end = Math.min(start + WINDOW, dayEnd);
      const pieces = buildPieces(segments, start, end);
      if (pieces.length === 0) return;
      destroyPlayer();
      pendingPos.current = null;
      const w = { start, end, pieces };
      setWin(w);
      winRef.current = w;
      setWall(start);
      setLoadingVideo(true);

      const v = videoRef.current;
      if (!v) return;
      const url = api.vodUrl(camera.slug, start, end);
      const onReady = () => {
        v.playbackRate = speed;
        if (autoplay) void v.play().catch(() => setPlaying(false));
      };
      if (v.canPlayType("application/vnd.apple.mpegurl")) {
        v.src = url; // Safari / iPhone: HLS bawaan
        v.addEventListener("loadedmetadata", onReady, { once: true });
      } else if (Hls.isSupported()) {
        const hls = new Hls({ maxBufferLength: 30, backBufferLength: 30 });
        hlsRef.current = hls;
        hls.on(Hls.Events.MANIFEST_PARSED, onReady);
        hls.on(Hls.Events.ERROR, (_e, data) => {
          if (data.fatal) {
            setLoadingVideo(false);
            setError(data.response?.code === 401 || data.response?.code === 403
              ? "Akses rekaman ditolak — coba login ulang."
              : "Gagal memutar rekaman (Frigate tidak terjangkau atau file rekaman hilang).");
            hls.destroy();
            hlsRef.current = null;
          }
        });
        hls.loadSource(url);
        hls.attachMedia(v);
      } else {
        setError("Browser ini tidak bisa memutar HLS.");
      }
    },
    [camera, segments, dayEnd, destroyPlayer, speed],
  );

  // Setelah segmen hari dimuat: buka waktu dari URL (sekali), bila ada.
  useEffect(() => {
    if (!segments || pendingSeek.current == null) return;
    const t = pendingSeek.current;
    pendingSeek.current = null;
    if (t >= dayStart && t < dayEnd) openAt(t, false);
  }, [segments, dayStart, dayEnd, openAt]);

  // Ganti kamera/hari -> hentikan pemutaran lama.
  useEffect(() => {
    destroyPlayer();
    setWin(null);
    setWall(null);
    setPlaying(false);
  }, [cameraId, day, destroyPlayer]);

  const seekTo = useCallback(
    (t: number) => {
      const w = winRef.current;
      const v = videoRef.current;
      if (w && v && t >= w.start && t < w.end) {
        const current = v.currentTime ? wallAt(w.pieces, v.currentTime) : null;
        const pos = videoAt(w.pieces, t, current != null && t < current);
        if (pos != null) {
          if (v.readyState < 1) pendingPos.current = pos;
          else v.currentTime = pos;
          setWall(wallAt(w.pieces, pos));
          return;
        }
      }
      openAt(Math.max(dayStart, Math.min(t, dayEnd - 1)), playing || !w);
    },
    [openAt, dayStart, dayEnd, playing],
  );

  function onTimeUpdate() {
    const w = winRef.current;
    const v = videoRef.current;
    if (w && v) setWall(wallAt(w.pieces, v.currentTime));
  }

  function onEnded() {
    const w = winRef.current;
    if (w && w.end < dayEnd && segments?.some((s) => s.end > w.end)) openAt(w.end, true);
    else setPlaying(false);
  }

  function togglePlay() {
    const v = videoRef.current;
    if (!v) return;
    if (!win) {
      openAt(wall ?? segments?.[0]?.start ?? dayStart, true);
      return;
    }
    if (v.paused) void v.play();
    else v.pause();
  }

  function changeSpeed(s: number) {
    setSpeed(s);
    if (videoRef.current) videoRef.current.playbackRate = s;
  }

  function snapshot() {
    const v = videoRef.current;
    if (!v || !v.videoWidth || !camera) return;
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")?.drawImage(v, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      const stamp = new Date((wall ?? 0) * 1000).toISOString().replace(/[:.]/g, "-").slice(0, 19);
      a.download = `${camera.slug}-${stamp}.png`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }, "image/png");
  }

  function fullscreen() {
    const v = videoRef.current as (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null;
    if (!v) return;
    if (v.requestFullscreen) void v.requestFullscreen().catch(() => v.webkitEnterFullscreen?.());
    else v.webkitEnterFullscreen?.();
  }

  const clipStart = wall ?? win?.start ?? null;
  const recentDays = days.slice(-14).reverse();
  const hasRecording = (segments?.length ?? 0) > 0;

  if (cams.data && cameras.length === 0) {
    return <p className="text-sm text-muted">Belum ada kamera aktif — belum ada rekaman untuk diputar.</p>;
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block text-xs text-muted">Kamera</span>
          <select className={`${inputClass} w-auto`} value={cameraId ?? ""}
            onChange={(e) => setCameraId(Number(e.target.value))}>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>{c.name}{c.status === "disabled" ? " (nonaktif)" : ""}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted">Tanggal</span>
          <input type="date" className={`${inputClass} w-auto`} value={day} max={toDayString(Date.now() / 1000)}
            onChange={(e) => e.target.value && setDay(e.target.value)} />
        </label>
        {recentDays.length > 0 && (
          <div className="flex flex-wrap gap-1.5" aria-label="Hari dengan rekaman">
            {recentDays.map((d) => (
              <button key={d} onClick={() => setDay(d)} aria-pressed={d === day}
                className={`rounded-full border px-2.5 py-1 text-xs ${
                  d === day ? "border-primary bg-primary/15 text-white" : "border-line text-slate-300 hover:text-white"
                }`}>
                {new Date(`${d}T00:00:00`).toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" })}
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <div className="overflow-hidden rounded-xl border border-line bg-black">
        <div className="relative aspect-video">
          <video
            ref={videoRef}
            className="h-full w-full object-contain"
            playsInline
            muted
            onTimeUpdate={onTimeUpdate}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onPlaying={() => setLoadingVideo(false)}
            onLoadedData={() => setLoadingVideo(false)}
            onLoadedMetadata={(e) => {
              if (pendingPos.current != null) {
                e.currentTarget.currentTime = pendingPos.current;
                pendingPos.current = null;
              }
            }}
            onEnded={onEnded}
          />
          {!win && (
            <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-sm text-muted">
              {segments == null ? "Memuat rekaman…" : hasRecording
                ? "Pilih waktu di timeline atau tekan Putar."
                : "Tidak ada rekaman pada tanggal ini."}
            </div>
          )}
          {loadingVideo && win && (
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
            </div>
          )}
          <div className="pointer-events-none absolute left-2.5 top-2.5 rounded bg-black/60 px-2 py-1 font-mono text-sm text-white">
            {camera?.name} · {wall ? `${new Date(wall * 1000).toLocaleDateString("id-ID")} ${clock(wall)}` : day}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 border-t border-line bg-card p-2.5">
          <Button variant="secondary" className="!px-2.5" onClick={() => wall && seekTo(wall - 60)} disabled={!win} aria-label="Mundur 1 menit">−1m</Button>
          <Button variant="secondary" className="!px-2.5" onClick={() => wall && seekTo(wall - 10)} disabled={!win} aria-label="Mundur 10 detik">−10s</Button>
          <Button onClick={togglePlay} disabled={!hasRecording} className="min-w-20">{playing ? "Jeda" : "Putar"}</Button>
          <Button variant="secondary" className="!px-2.5" onClick={() => wall && seekTo(wall + 10)} disabled={!win} aria-label="Maju 10 detik">+10s</Button>
          <Button variant="secondary" className="!px-2.5" onClick={() => wall && seekTo(wall + 60)} disabled={!win} aria-label="Maju 1 menit">+1m</Button>
          <select aria-label="Kecepatan" value={speed} onChange={(e) => changeSpeed(Number(e.target.value))}
            className="rounded-lg border border-line bg-navy-900 px-2 py-2 text-sm text-white">
            {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
          </select>
          <span className="ml-auto flex flex-wrap items-center gap-1.5">
            <Button variant="secondary" onClick={snapshot} disabled={!win}>Snapshot</Button>
            <select aria-label="Durasi unduhan" value={clipMin} onChange={(e) => setClipMin(Number(e.target.value))}
              className="rounded-lg border border-line bg-navy-900 px-2 py-2 text-sm text-white">
              {CLIP_MINUTES.map((m) => <option key={m} value={m}>{m} mnt</option>)}
            </select>
            {camera && clipStart ? (
              <a href={api.clipUrl(camera.id, clipStart, clipStart + clipMin * 60)} download
                className="rounded-lg border border-line bg-card px-3.5 py-2 text-sm font-medium text-slate-200 hover:bg-card-hover"
                title={`Unduh MP4 mulai ${clock(clipStart)}`}>
                Unduh
              </a>
            ) : (
              <Button variant="secondary" disabled>Unduh</Button>
            )}
            <Button variant="secondary" onClick={fullscreen} disabled={!win} aria-label="Layar penuh">⛶</Button>
          </span>
        </div>
      </div>

      {segments && (
        <div className="space-y-4 rounded-xl border border-line bg-card p-4">
          <div>
            <div className="mb-1.5 flex justify-between text-xs text-muted">
              <span>24 jam</span>
              <span className="flex gap-3">
                <span><span className="mr-1 inline-block h-2 w-3 rounded-sm bg-primary/60" />Rekaman</span>
                <span><span className="mr-1 inline-block h-2 w-3 rounded-sm bg-warning/80" />Ada gerakan</span>
              </span>
            </div>
            <Timeline from={dayStart} to={dayEnd} segments={segments} cursor={wall} tickEvery={3 * 3600}
              onSeek={seekTo} label="Timeline 24 jam" highlight={{ from: hourStart, to: hourStart + 3600 }} />
          </div>
          <div>
            <div className="mb-1.5 text-xs text-muted">Jam {clock(hourStart, false)}–{clock(hourStart + 3600, false)} (klik untuk posisi tepat)</div>
            <Timeline from={hourStart} to={hourStart + 3600} segments={segments} cursor={wall} tickEvery={600}
              onSeek={seekTo} label="Timeline 1 jam" />
          </div>
          <div className="grid grid-cols-6 gap-1 sm:grid-cols-12" aria-label="Pilih jam">
            {Array.from({ length: 24 }, (_, h) => {
              const from = dayStart + h * 3600;
              const has = segments.some((s) => s.end > from && s.start < from + 3600);
              return (
                <button key={h} disabled={!has} onClick={() => seekTo(from)}
                  className={`rounded-md py-1.5 text-xs ${
                    hourStart === from && wall != null ? "bg-primary text-white"
                      : has ? "bg-navy-800 text-slate-200 hover:bg-card-hover" : "text-slate-600"
                  }`}>
                  {String(h).padStart(2, "0")}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
