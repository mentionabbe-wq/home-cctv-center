import { useState } from "react";
import { useNavigate } from "react-router";
import { relativeTime } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";
import { Button, inputClass } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { api, type RecordingCameraStatus } from "../services/api";
import { localDayStart, toDayString } from "../services/vodmap";

function RecState({ c }: { c: RecordingCameraStatus }) {
  if (c.error) return <StatusBadge tone="offline">{c.error}</StatusBadge>;
  if (!c.record_enabled) return <StatusBadge tone="neutral">Rekaman dimatikan</StatusBadge>;
  if (c.status === "disabled") return <StatusBadge tone="neutral">Kamera nonaktif</StatusBadge>;
  if (c.recording) return <StatusBadge tone="online">Merekam</StatusBadge>;
  return <StatusBadge tone="warning">Tidak merekam</StatusBadge>;
}

export function RecordingsPage() {
  const navigate = useNavigate();
  const { data, error, loading } = usePolling(api.recordingStatus, 60_000);
  const cams = data?.cameras ?? [];
  const today = toDayString(Date.now() / 1000);
  const [search, setSearch] = useState({ camera: "", day: today, time: "08:00" });
  const cameraId = search.camera || (cams[0] ? String(cams[0].camera_id) : "");

  function open(e: React.FormEvent) {
    e.preventDefault();
    if (!cameraId) return;
    const [h, m] = search.time.split(":").map(Number);
    const t = localDayStart(search.day) + h * 3600 + m * 60;
    navigate(`/playback?camera=${cameraId}&t=${Math.floor(t)}`);
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <section className="rounded-xl border border-line bg-card p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-200">Cari rekaman</h2>
        <form onSubmit={open} className="flex flex-wrap items-end gap-3">
          <label className="space-y-1">
            <span className="block text-xs text-muted">Kamera</span>
            <select className={`${inputClass} w-auto`} value={cameraId}
              onChange={(e) => setSearch({ ...search, camera: e.target.value })}>
              {cams.map((c) => <option key={c.camera_id} value={c.camera_id}>{c.name}</option>)}
            </select>
          </label>
          <label className="space-y-1">
            <span className="block text-xs text-muted">Tanggal</span>
            <input type="date" className={`${inputClass} w-auto`} value={search.day} max={today}
              onChange={(e) => setSearch({ ...search, day: e.target.value })} />
          </label>
          <label className="space-y-1">
            <span className="block text-xs text-muted">Jam</span>
            <input type="time" className={`${inputClass} w-auto`} value={search.time}
              onChange={(e) => setSearch({ ...search, time: e.target.value || "00:00" })} />
          </label>
          <Button type="submit" disabled={!cameraId}>Putar</Button>
        </form>
      </section>

      <section className="rounded-xl border border-line bg-card p-5">
        <h2 className="text-sm font-semibold text-slate-200">Status rekaman 24/7</h2>
        <p className="mt-1 text-xs text-muted">
          Main stream direkam terus-menerus tanpa transcoding. Retensi {data?.retention_days ?? "-"} hari: rekaman lebih
          lama dihapus otomatis oleh Frigate; aplikasi ini tidak pernah menghapus rekaman di dalam masa retensi.
        </p>
        {loading && !data && <p className="mt-3 text-sm text-muted">Memuat…</p>}
        {error && <p className="mt-3 text-sm text-offline">{error}</p>}
        {data && cams.length === 0 && <p className="mt-3 text-sm text-muted">Belum ada kamera aktif.</p>}
        <ul className="mt-3 divide-y divide-line">
          {cams.map((c) => {
            const retentionOk = c.days != null && c.days >= (data?.retention_days ?? 7);
            return (
              <li key={c.camera_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-white">{c.name}</span>
                    <RecState c={c} />
                  </div>
                  <div className="mt-0.5 text-xs text-muted">
                    Segmen terakhir: {c.last_segment_end ? relativeTime(new Date(c.last_segment_end * 1000).toISOString()) : "–"}
                    {" · "}
                    {c.days != null
                      ? <>Tersimpan {c.days} hari{c.oldest_day && ` (sejak ${new Date(`${c.oldest_day}T00:00:00`).toLocaleDateString("id-ID")})`}
                          {retentionOk ? " · retensi penuh" : ""}</>
                      : "Hari tersimpan: –"}
                  </div>
                </div>
                <Button variant="secondary" onClick={() => navigate(`/playback?camera=${c.camera_id}`)}>Playback</Button>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
