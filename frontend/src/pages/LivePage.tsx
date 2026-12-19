import { useEffect, useState } from "react";
import { Link } from "react-router";
import { LayoutSwitcher, LiveGrid, useGridLayout } from "../components/LiveGrid";
import { useCameras } from "../hooks/useCameras";

const HIDDEN_KEY = "cctv.liveHidden";

export function LivePage() {
  const cams = useCameras();
  const [layout, setLayout] = useGridLayout(4);
  const [hidden, setHidden] = useState<string[]>(() => {
    try {
      const v = JSON.parse(localStorage.getItem(HIDDEN_KEY) ?? "[]");
      return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
    } catch {
      return [];
    }
  });
  useEffect(() => localStorage.setItem(HIDDEN_KEY, JSON.stringify(hidden)), [hidden]);

  const active = (cams.data ?? []).filter((c) => c.status === "active");
  const shown = active.filter((c) => !hidden.includes(c.slug));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Pilih kamera">
          {active.map((c) => {
            const on = !hidden.includes(c.slug);
            return (
              <button
                key={c.id}
                onClick={() => setHidden(on ? [...hidden, c.slug] : hidden.filter((s) => s !== c.slug))}
                aria-pressed={on}
                className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm ${
                  on ? "border-primary bg-primary/15 text-white" : "border-line text-muted"
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${c.health.online ? "bg-online" : "bg-offline"}`} />
                {c.name}
              </button>
            );
          })}
        </div>
        {active.length > 0 && <LayoutSwitcher value={layout} onChange={setLayout} />}
      </div>

      {cams.loading && !cams.data && <p className="text-sm text-muted">Memuat kamera…</p>}
      {cams.data && active.length === 0 && (
        <p className="text-sm text-muted">
          Belum ada kamera aktif. Kelola di <Link to="/cameras" className="text-primary hover:underline">Camera Management</Link>.
        </p>
      )}
      {active.length > 0 && shown.length === 0 && (
        <p className="text-sm text-muted">Semua kamera disembunyikan — pilih kamera di atas.</p>
      )}
      {shown.length > 0 && <LiveGrid cameras={shown} layout={layout} />}
      <p className="text-xs text-muted">
        Grid memakai sub stream (hemat data). Tekan HD atau layar penuh untuk main stream. Stream otomatis dijeda
        saat tile tidak terlihat atau aplikasi di latar belakang.
      </p>
    </div>
  );
}
