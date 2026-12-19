import { Link } from "react-router";
import { SOURCE_INFO } from "../components/CameraForm";
import { relativeTime } from "../components/format";
import { CameraStatusBadge } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useCameras } from "../hooks/useCameras";
import type { Camera } from "../services/api";

const BRAND_LABEL = { tplink: "TP-Link/Tapo", bardi: "Bardi", other: "Lainnya" } as const;

function Health({ c }: { c: Camera }) {
  if (c.status !== "active") return <span className="text-muted">–</span>;
  if (c.health.online) return <span className="text-online">Online</span>;
  if (c.health.online === false)
    return <span className="text-offline" title={c.health.detail ?? undefined}>Offline · {relativeTime(c.health.last_online_at)}</span>;
  return <span className="text-muted">Memeriksa…</span>;
}

export function CamerasPage() {
  const { user } = useAuth();
  const cams = useCameras();
  const canManage = user?.role === "admin" || user?.role === "operator";
  const list = cams.data ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">
          {list.length} kamera · alur: draft → uji kompatibilitas → aktif. Kredensial disimpan terenkripsi di server.
        </p>
        {canManage && (
          <Link to="/cameras/new" className="rounded-lg bg-primary px-3.5 py-2 text-sm font-medium text-white hover:bg-primary-hover">
            + Tambah kamera
          </Link>
        )}
      </div>

      {cams.error && <p className="text-sm text-offline">{cams.error}</p>}
      {cams.data && list.length === 0 && (
        <div className="rounded-xl border border-dashed border-line p-8 text-center text-sm text-muted">
          Belum ada kamera. {canManage ? "Klik Tambah kamera untuk memulai wizard." : "Minta admin/operator menambahkan kamera."}
        </div>
      )}

      {/* Mobile: kartu */}
      <ul className="space-y-2 md:hidden">
        {list.map((c) => (
          <li key={c.id}>
            <Link to={`/cameras/${c.id}`} className="block rounded-xl border border-line bg-card p-4 hover:bg-card-hover">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-medium text-white">{c.name}</div>
                  <div className="text-xs text-muted">{BRAND_LABEL[c.brand]} · {c.host} · {SOURCE_INFO[c.source_type].label}</div>
                </div>
                <CameraStatusBadge status={c.status} />
              </div>
              <div className="mt-2 text-xs"><Health c={c} /></div>
            </Link>
          </li>
        ))}
      </ul>

      {/* Desktop: tabel */}
      {list.length > 0 && (
        <div className="hidden overflow-hidden rounded-xl border border-line md:block">
          <table className="w-full text-sm">
            <thead className="bg-card text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-2.5 font-medium">Kamera</th>
                <th className="px-4 py-2.5 font-medium">Alamat</th>
                <th className="px-4 py-2.5 font-medium">Metode</th>
                <th className="px-4 py-2.5 font-medium">Resolusi</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Kondisi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {list.map((c) => (
                <tr key={c.id} className="hover:bg-card/60">
                  <td className="px-4 py-3">
                    <Link to={`/cameras/${c.id}`} className="font-medium text-white hover:text-primary">{c.name}</Link>
                    <div className="text-xs text-muted">{BRAND_LABEL[c.brand]}{c.model ? ` · ${c.model}` : ""}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{c.host}</td>
                  <td className="px-4 py-3 text-slate-300">{SOURCE_INFO[c.source_type].label}</td>
                  <td className="px-4 py-3 text-slate-300">
                    {c.main_resolution ?? "–"}
                    {c.sub_resolution && <span className="text-muted"> / {c.sub_resolution}</span>}
                  </td>
                  <td className="px-4 py-3"><CameraStatusBadge status={c.status} /></td>
                  <td className="px-4 py-3"><Health c={c} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
