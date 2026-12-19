import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { CATEGORY_LABEL, CATEGORY_TEXT, CATEGORY_TONE, durationText, labelText } from "../components/eventLabels";
import { Alert, Button, inputClass } from "../components/ui";
import { useCameras } from "../hooks/useCameras";
import { api, type DetectionEvent, type MotionPeriod } from "../services/api";
import { clock, localDayStart, toDayString } from "../services/vodmap";

type Tab = "all" | "person" | "vehicle" | "animal" | "motion";
const TABS: { id: Tab; label: string }[] = [
  { id: "all", label: "Semua deteksi" },
  { id: "person", label: CATEGORY_LABEL.person },
  { id: "vehicle", label: CATEGORY_LABEL.vehicle },
  { id: "animal", label: CATEGORY_LABEL.animal },
  { id: "motion", label: "Gerakan" },
];
const PAGE = 48;

function playbackLink(cameraId: number | undefined, t: number) {
  return cameraId ? `/playback?camera=${cameraId}&t=${Math.floor(t - 5)}` : "/playback";
}

function EventModal({ ev, cameraId, onClose }: { ev: DetectionEvent; cameraId?: number; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3" onClick={onClose}
      role="dialog" aria-modal="true" aria-label={`Detail ${labelText(ev.label)}`}>
      <div className="w-full max-w-3xl overflow-hidden rounded-xl border border-line bg-card" onClick={(e) => e.stopPropagation()}>
        <img src={ev.has_snapshot ? api.eventSnapshotUrl(ev.id) : api.eventThumbUrl(ev.id)} alt=""
          className="max-h-[65vh] w-full bg-black object-contain" />
        <div className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div>
            <div className="flex items-center gap-2">
              <span className={`rounded px-2 py-0.5 text-xs font-semibold ${CATEGORY_TONE[ev.category]}`}>{labelText(ev.label)}</span>
              {ev.score != null && <span className="text-sm text-slate-300">{Math.round(ev.score * 100)}% yakin</span>}
            </div>
            <div className="mt-1 text-sm text-muted">
              {ev.camera_name} · {new Date(ev.start * 1000).toLocaleDateString("id-ID")} {clock(ev.start)} · {durationText(ev.start, ev.end)}
              {ev.zones.length > 0 && ` · zona ${ev.zones.join(", ")}`}
            </div>
          </div>
          <div className="flex gap-2">
            <Link to={playbackLink(cameraId, ev.start)}
              className="rounded-lg bg-primary px-3.5 py-2 text-sm font-medium text-white hover:bg-primary-hover">
              Putar rekaman
            </Link>
            <Button variant="secondary" onClick={onClose}>Tutup</Button>
          </div>
        </div>
      </div>
    </div>
  );
}

export function EventsPage() {
  const cams = useCameras();
  const cameras = useMemo(
    () => (cams.data ?? []).filter((c) => c.status === "active" || c.status === "disabled"),
    [cams.data],
  );
  const idBySlug = useMemo(() => Object.fromEntries(cameras.map((c) => [c.slug, c.id])), [cameras]);
  const [cameraId, setCameraId] = useState<number | "">("");
  const [tab, setTab] = useState<Tab>("all");
  const [day, setDay] = useState(() => toDayString(Date.now() / 1000));
  const [events, setEvents] = useState<DetectionEvent[] | null>(null);
  const [motion, setMotion] = useState<(MotionPeriod & { cameraId: number; cameraName: string })[] | null>(null);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<DetectionEvent | null>(null);

  const after = localDayStart(day);
  const before = after + 86400;
  const noDetection = cameras.length > 0 && cameras.every((c) => !c.detect_enabled);

  const loadEvents = useCallback(
    async (cursor?: number) => {
      const list = await api.events({
        camera_id: cameraId === "" ? undefined : cameraId,
        category: tab === "motion" ? undefined : tab,
        after,
        before: cursor ?? before,
        limit: PAGE,
      });
      setMore(list.length === PAGE);
      setEvents((prev) => (cursor && prev ? [...prev, ...list.filter((e) => !prev.some((p) => p.id === e.id))] : list));
    },
    [cameraId, tab, after, before],
  );

  useEffect(() => {
    setError(null);
    if (tab === "motion") {
      setMotion(null);
      const targets = cameraId === "" ? cameras : cameras.filter((c) => c.id === cameraId);
      Promise.all(targets.map((c) =>
        api.motion(c.id, after, before).then((ps) => ps.map((p) => ({ ...p, cameraId: c.id, cameraName: c.name }))),
      ))
        .then((all) => setMotion(all.flat().sort((a, b) => b.start - a.start)))
        .catch((e: Error) => { setMotion([]); setError(e.message); });
    } else {
      setEvents(null);
      loadEvents().catch((e: Error) => { setEvents([]); setError(e.message); });
    }
  }, [tab, cameraId, cameras, after, before, loadEvents]);

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block text-xs text-muted">Kamera</span>
          <select className={`${inputClass} w-auto`} value={cameraId}
            onChange={(e) => setCameraId(e.target.value === "" ? "" : Number(e.target.value))}>
            <option value="">Semua kamera</option>
            {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted">Tanggal</span>
          <input type="date" className={`${inputClass} w-auto`} value={day} max={toDayString(Date.now() / 1000)}
            onChange={(e) => e.target.value && setDay(e.target.value)} />
        </label>
      </div>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Jenis event">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={`rounded-full border px-3 py-1 text-sm ${
              tab === t.id ? "border-primary bg-primary/15 text-white" : "border-line text-slate-300 hover:text-white"
            }`}>
            {t.label}
          </button>
        ))}
      </div>

      {noDetection && tab !== "motion" && (
        <Alert tone="info">
          Deteksi AI belum aktif di kamera mana pun. Aktifkan per kamera di{" "}
          <Link to="/cameras" className="underline">Camera Management</Link> → Ubah → Deteksi AI.
        </Alert>
      )}
      {error && <Alert tone="error">{error}</Alert>}

      {tab !== "motion" && (
        <>
          {events == null && !error && <p className="text-sm text-muted">Memuat event…</p>}
          {events && events.length === 0 && !error && (
            <p className="rounded-xl border border-dashed border-line p-8 text-center text-sm text-muted">
              Tidak ada deteksi pada tanggal ini.
            </p>
          )}
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {(events ?? []).map((ev) => (
              <li key={ev.id}>
                <button onClick={() => setOpen(ev)}
                  className="block w-full overflow-hidden rounded-xl border border-line bg-card text-left hover:border-primary">
                  <div className="relative aspect-video bg-black">
                    <img src={api.eventThumbUrl(ev.id)} alt="" loading="lazy" className="h-full w-full object-cover"
                      onError={(e) => ((e.target as HTMLImageElement).style.visibility = "hidden")} />
                    <span className={`absolute left-1.5 top-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] font-semibold ${CATEGORY_TEXT[ev.category]}`}>
                      {labelText(ev.label)}
                    </span>
                    {ev.score != null && (
                      <span className="absolute right-1.5 top-1.5 rounded bg-black/75 px-1.5 py-0.5 text-[11px] text-white">
                        {Math.round(ev.score * 100)}%
                      </span>
                    )}
                  </div>
                  <div className="p-2.5">
                    <div className="truncate text-sm text-white">{ev.camera_name}</div>
                    <div className="text-xs text-muted">{clock(ev.start)} · {durationText(ev.start, ev.end)}</div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
          {more && events && (
            <div className="text-center">
              <Button variant="secondary" onClick={() => void loadEvents(events[events.length - 1].start)}>Muat lebih banyak</Button>
            </div>
          )}
        </>
      )}

      {tab === "motion" && (
        <section className="rounded-xl border border-line bg-card p-4">
          <p className="mb-2 text-xs text-muted">
            Periode gerakan dari rekaman (termasuk yang tidak dikenali sebagai objek). Gerakan berdekatan (&lt; 30 dtk) digabung.
          </p>
          {motion == null && !error && <p className="text-sm text-muted">Memuat…</p>}
          {motion && motion.length === 0 && <p className="text-sm text-muted">Tidak ada gerakan tercatat pada tanggal ini.</p>}
          <ul className="divide-y divide-line">
            {(motion ?? []).map((m) => (
              <li key={`${m.cameraId}-${m.start}`} className="flex flex-wrap items-center justify-between gap-3 py-2 text-sm">
                <span>
                  <span className="font-mono text-white">{clock(m.start)}–{clock(m.end)}</span>
                  <span className="ml-2 text-muted">{m.cameraName} · {durationText(m.start, m.end)}</span>
                  {m.objects > 0 && <span className="ml-2 rounded bg-primary/20 px-1.5 py-0.5 text-[11px] text-blue-200">ada objek</span>}
                </span>
                <Link to={playbackLink(m.cameraId, m.start)} className="text-primary hover:underline">Putar</Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {open && <EventModal ev={open} cameraId={idBySlug[open.camera]} onClose={() => setOpen(null)} />}
    </div>
  );
}
