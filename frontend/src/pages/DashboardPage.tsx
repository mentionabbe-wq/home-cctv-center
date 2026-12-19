import { Link } from "react-router";
import { CATEGORY_TONE, labelText } from "../components/eventLabels";
import { formatBytes, formatDateTime, relativeTime } from "../components/format";
import { LayoutSwitcher, LiveGrid, useGridLayout } from "../components/LiveGrid";
import { SummaryCard, UsageBar } from "../components/SummaryCard";
import { useAuth } from "../hooks/useAuth";
import { useCameras } from "../hooks/useCameras";
import { usePolling } from "../hooks/usePolling";
import { api, type ActivityItem } from "../services/api";

const ACTIVITY_LABEL: Record<string, { text: string; tone: string }> = {
  "camera.online": { text: "kembali online", tone: "text-online" },
  "camera.offline": { text: "offline", tone: "text-offline" },
  "camera.activate": { text: "diaktifkan", tone: "text-primary" },
  "camera.disable": { text: "dinonaktifkan", tone: "text-warning" },
  "camera.create": { text: "ditambahkan", tone: "text-slate-300" },
  "camera.delete": { text: "dihapus", tone: "text-slate-300" },
};

function ActivityRow({ item }: { item: ActivityItem }) {
  const label = ACTIVITY_LABEL[item.action] ?? { text: item.action, tone: "text-slate-300" };
  return (
    <li className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <span className="min-w-0 truncate">
        <span className="text-white">{item.camera_name ?? item.target ?? "Kamera"}</span>{" "}
        <span className={label.tone}>{label.text}</span>
      </span>
      <time className="shrink-0 text-xs text-muted" title={formatDateTime(item.ts)}>
        {relativeTime(item.ts)}
      </time>
    </li>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const cams = useCameras();
  const status = usePolling(api.systemStatus, 30_000);
  const activity = usePolling(() => api.activity(8), 30_000);
  const detections = usePolling(() => api.events({ limit: 6 }).catch(() => []), 30_000);
  const [layout, setLayout] = useGridLayout(4);

  const active = (cams.data ?? []).filter((c) => c.status === "active");
  const s = status.data;
  const recording = active.filter((c) => c.record_enabled && c.health.online).length;
  const recordingTarget = active.filter((c) => c.record_enabled).length;
  const canManage = user?.role === "admin" || user?.role === "operator";

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <SummaryCard label="Total kamera" value={s?.cameras.total ?? "–"}
          hint={s ? `${s.cameras.active} aktif · ${s.cameras.draft} belum aktif` : undefined} />
        <SummaryCard label="Online" tone="online" value={s?.cameras.online ?? "–"} />
        <SummaryCard label="Offline" tone={s && s.cameras.offline > 0 ? "offline" : "default"}
          value={s?.cameras.offline ?? "–"} />
        <SummaryCard
          label="Rekaman"
          tone={recordingTarget === 0 ? "default" : recording === recordingTarget ? "online" : "warning"}
          value={recordingTarget === 0 ? "–" : `${recording}/${recordingTarget}`}
          hint={s ? `24/7 · retensi ${s.retention_days} hari` : undefined}
        />
        <div className="col-span-2 lg:col-span-1">
        <SummaryCard
          label="Penyimpanan"
          tone={s?.storage.level === "critical" ? "offline" : s?.storage.level === "warning" ? "warning" : "default"}
          value={s?.storage.available ? `${Math.round(s.storage.used_percent)}%` : "–"}
          hint={s?.storage.available ? `sisa ${formatBytes(s.storage.free_bytes)} dari ${formatBytes(s.storage.total_bytes)}` : "HDD tidak terbaca"}
        >
          {s?.storage.available && (
            <UsageBar percent={s.storage.used_percent} warn={s.thresholds.warn} critical={s.thresholds.critical} />
          )}
        </SummaryCard>
        </div>
      </div>

      {s && !s.frigate.reachable && (
        <div className="rounded-xl border border-offline/40 bg-offline/10 p-3 text-sm text-offline">
          Frigate NVR tidak terjangkau — live view dan rekaman berhenti. Cek <Link to="/system" className="underline">System Monitoring</Link>.
        </div>
      )}
      {s?.storage.level === "warning" || s?.storage.level === "critical" ? (
        <div className="rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm text-warning">
          HDD rekaman {Math.round(s.storage.used_percent)}% terisi. Bila penuh, rekaman tertua akan dihapus lebih awal
          dari retensi {s.retention_days} hari.
        </div>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-[1fr_18rem]">
        <section className="min-w-0 space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-slate-200">Live</h2>
            {active.length > 0 && <LayoutSwitcher value={layout} onChange={setLayout} />}
          </div>
          {cams.loading && !cams.data && <p className="text-sm text-muted">Memuat kamera…</p>}
          {cams.error && <p className="text-sm text-offline">Gagal memuat kamera: {cams.error}</p>}
          {cams.data && active.length === 0 && (
            <div className="rounded-xl border border-dashed border-line p-8 text-center">
              <p className="text-slate-200">Belum ada kamera aktif.</p>
              <p className="mt-1 text-sm text-muted">Tambahkan kamera, uji kompatibilitasnya, lalu aktifkan.</p>
              {canManage && (
                <Link to="/cameras/new" className="mt-4 inline-block rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover">
                  Tambah kamera
                </Link>
              )}
            </div>
          )}
          {active.length > 0 && <LiveGrid cameras={active} layout={layout} />}
        </section>

        <div className="space-y-5">
        <aside className="rounded-xl border border-line bg-card p-4">
          <div className="flex items-baseline justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Deteksi terbaru</h2>
            <Link to="/events" className="text-xs text-primary hover:underline">Semua</Link>
          </div>
          {detections.data && detections.data.length === 0 && (
            <p className="mt-2 text-sm text-muted">Belum ada deteksi AI.</p>
          )}
          <ul className="mt-2 space-y-2">
            {(detections.data ?? []).map((ev) => (
              <li key={ev.id}>
                <Link to="/events" className="flex items-center gap-2.5 rounded-lg hover:bg-card-hover">
                  <img src={api.eventThumbUrl(ev.id)} alt="" loading="lazy"
                    className="h-10 w-16 shrink-0 rounded bg-black object-cover" />
                  <span className="min-w-0 text-sm">
                    <span className={`rounded px-1.5 py-0.5 text-[11px] font-semibold ${CATEGORY_TONE[ev.category]}`}>
                      {labelText(ev.label)}
                    </span>
                    <span className="ml-1.5 text-slate-200">{ev.camera_name}</span>
                    <span className="block text-xs text-muted">{relativeTime(new Date(ev.start * 1000).toISOString())}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </aside>
        <aside className="rounded-xl border border-line bg-card p-4">
          <h2 className="text-sm font-semibold text-slate-200">Aktivitas terbaru</h2>
          {activity.data && activity.data.length === 0 && (
            <p className="mt-2 text-sm text-muted">Belum ada aktivitas.</p>
          )}
          <ul className="mt-2 divide-y divide-line">
            {(activity.data ?? []).map((a) => (
              <ActivityRow key={a.id} item={a} />
            ))}
          </ul>
        </aside>
        </div>
      </div>
    </div>
  );
}
