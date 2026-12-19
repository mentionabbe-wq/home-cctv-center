import { formatBytes, formatDuration } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";
import { UsageBar } from "../components/SummaryCard";
import { usePolling } from "../hooks/usePolling";
import { api, type ComponentStatus } from "../services/api";

function ComponentCard({ title, status }: { title: string; status: ComponentStatus }) {
  const warn = status.ok && status.detail?.startsWith("Peringatan");
  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-medium text-slate-200">{title}</h3>
        <StatusBadge tone={!status.ok ? "offline" : warn ? "warning" : "online"}>
          {status.ok ? (warn ? "Perhatian" : "OK") : "Bermasalah"}
        </StatusBadge>
      </div>
      <p className="mt-2 text-sm text-muted">{status.detail ?? "-"}</p>
    </div>
  );
}

const fmt = (v: number | null | undefined, unit = "") => (v == null ? "–" : `${v.toLocaleString("id-ID")}${unit}`);

function FrigatePanel() {
  const { data } = usePolling(api.frigateSummary, 15_000);
  if (!data) return null;
  if (!data.reachable) return null;
  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <div className="rounded-xl border border-line bg-card p-4">
        <h3 className="text-sm font-medium text-slate-200">Stream kamera (Frigate)</h3>
        {data.cameras && data.cameras.length > 0 ? (
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[28rem] text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th className="py-1.5 pr-3 font-medium">Kamera</th>
                  <th className="py-1.5 pr-3 font-medium">FPS kamera</th>
                  <th className="py-1.5 pr-3 font-medium">FPS proses</th>
                  <th className="py-1.5 pr-3 font-medium">FPS deteksi</th>
                  <th className="py-1.5 font-medium">Terlewat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.cameras.map((c) => (
                  <tr key={c.slug}>
                    <td className="py-1.5 pr-3 text-slate-200">{c.name}</td>
                    <td className={`py-1.5 pr-3 ${c.camera_fps ? "text-online" : "text-offline"}`}>{fmt(c.camera_fps)}</td>
                    <td className="py-1.5 pr-3 text-slate-300">{fmt(c.process_fps)}</td>
                    <td className="py-1.5 pr-3 text-slate-300">{fmt(c.detection_fps)}</td>
                    <td className="py-1.5 text-slate-300">{fmt(c.skipped_fps)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="mt-2 text-sm text-muted">Belum ada kamera aktif.</p>
        )}
      </div>
      <div className="space-y-2 rounded-xl border border-line bg-card p-4 text-sm">
        <h3 className="font-medium text-slate-200">Frigate</h3>
        <div className="flex justify-between"><span className="text-muted">Versi</span><span className="text-slate-200">{data.version ?? "–"}</span></div>
        <div className="flex justify-between"><span className="text-muted">Uptime</span><span className="text-slate-200">{formatDuration(data.uptime_seconds)}</span></div>
        <div className="flex justify-between"><span className="text-muted">CPU sistem</span><span className="text-slate-200">{fmt(data.system_cpu_percent, "%")}</span></div>
        {(data.detectors ?? []).map((d) => (
          <div key={d.name} className="flex justify-between">
            <span className="text-muted">Detektor {d.name}</span>
            <span className="text-slate-200">{fmt(d.inference_speed_ms, " ms")}</span>
          </div>
        ))}
        {(data.gpus ?? []).map((g) => (
          <div key={g.name} className="flex justify-between">
            <span className="text-muted">GPU {g.name}</span>
            <span className="text-slate-200">{fmt(g.gpu_percent, "%")}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function StoragePanel() {
  const { data } = usePolling(api.systemStatus, 60_000);
  const st = data?.storage;
  if (!data || !st?.available) return null;
  return (
    <div className="rounded-xl border border-line bg-card p-4 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-medium text-slate-200">HDD rekaman</h3>
        <span className="text-muted">
          {formatBytes(st.used_bytes)} terpakai dari {formatBytes(st.total_bytes)} · sisa {formatBytes(st.free_bytes)}
        </span>
      </div>
      <UsageBar percent={st.used_percent} warn={data.thresholds.warn} critical={data.thresholds.critical} />
      <p className="mt-2 text-xs text-muted">
        Retensi {data.retention_days} hari · peringatan di {data.thresholds.warn}% dan {data.thresholds.critical}%.
        {st.same_device_as_data && " Rekaman satu disk dengan data aplikasi — sebaiknya HDD terpisah."}
      </p>
    </div>
  );
}

export function SystemMonitoringPage() {
  const { data, error, loading, updatedAt, refresh } = usePolling(api.readiness, 15_000);

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="text-sm text-muted">Status keseluruhan</span>
          {data && (
            <StatusBadge tone={data.status === "ok" ? "online" : "warning"}>
              {data.status === "ok" ? "Semua normal" : "Sebagian bermasalah"}
            </StatusBadge>
          )}
          {error && <StatusBadge tone="offline">Backend tidak terjangkau</StatusBadge>}
        </div>
        <div className="flex items-center gap-3 text-xs text-muted">
          {updatedAt && <span>Diperbarui {updatedAt.toLocaleTimeString("id-ID")}</span>}
          <button
            onClick={refresh}
            className="rounded-lg bg-primary px-3 py-1.5 text-sm font-medium text-white hover:bg-primary-hover"
          >
            Segarkan
          </button>
        </div>
      </div>

      {loading && !data && <p className="text-sm text-muted">Memuat status…</p>}
      {error && (
        <div className="rounded-xl border border-offline/40 bg-offline/10 p-4 text-sm text-offline">
          Gagal memuat status: {error}
        </div>
      )}

      {data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <ComponentCard title="Database" status={data.database} />
          <ComponentCard title="Frigate NVR" status={data.frigate} />
          <ComponentCard title="Penyimpanan rekaman (HDD)" status={data.recordings_storage} />
        </div>
      )}

      <StoragePanel />
      <FrigatePanel />

      {data && <p className="text-xs text-muted">Versi aplikasi {data.version}</p>}
    </div>
  );
}
