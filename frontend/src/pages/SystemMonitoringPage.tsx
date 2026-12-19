import { StatusBadge } from "../components/StatusBadge";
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

      {data && <p className="text-xs text-muted">Versi aplikasi {data.version}</p>}
    </div>
  );
}
