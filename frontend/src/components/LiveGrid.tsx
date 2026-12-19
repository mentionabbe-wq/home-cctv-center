import { useEffect, useMemo, useState } from "react";
import type { Camera } from "../services/api";
import { CameraTile } from "./CameraTile";

export type GridLayout = 1 | 2 | 4;

const LAYOUT_KEY = "cctv.gridLayout";

export function useGridLayout(defaultLayout: GridLayout = 4) {
  const [layout, setLayout] = useState<GridLayout>(() => {
    const saved = Number(localStorage.getItem(LAYOUT_KEY));
    return saved === 1 || saved === 2 || saved === 4 ? saved : defaultLayout;
  });
  useEffect(() => localStorage.setItem(LAYOUT_KEY, String(layout)), [layout]);
  return [layout, setLayout] as const;
}

export function LayoutSwitcher({ value, onChange }: { value: GridLayout; onChange: (v: GridLayout) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-line bg-card p-0.5" role="group" aria-label="Tata letak">
      {([1, 2, 4] as GridLayout[]).map((n) => (
        <button
          key={n}
          onClick={() => onChange(n)}
          aria-pressed={value === n}
          className={`rounded-md px-3 py-1 text-sm ${value === n ? "bg-primary text-white" : "text-slate-300 hover:text-white"}`}
        >
          {n}
        </button>
      ))}
    </div>
  );
}

const GRID_CLASS: Record<GridLayout, string> = {
  1: "grid-cols-1",
  2: "grid-cols-1 md:grid-cols-2",
  4: "grid-cols-1 sm:grid-cols-2",
};

/** Grid live. Kamera melebihi kapasitas tata letak dibagi per halaman. */
export function LiveGrid({ cameras, layout }: { cameras: Camera[]; layout: GridLayout }) {
  const [page, setPage] = useState(0);
  const pages = Math.max(1, Math.ceil(cameras.length / layout));
  useEffect(() => setPage((p) => Math.min(p, pages - 1)), [pages]);
  const visible = useMemo(() => cameras.slice(page * layout, page * layout + layout), [cameras, page, layout]);

  return (
    <div className="space-y-3">
      <div className={`grid gap-3 ${GRID_CLASS[layout]} ${layout === 1 ? "mx-auto max-w-5xl" : ""}`}>
        {visible.map((c) => (
          <CameraTile key={c.id} camera={c} />
        ))}
      </div>
      {pages > 1 && (
        <div className="flex items-center justify-center gap-2 text-sm">
          <button disabled={page === 0} onClick={() => setPage(page - 1)}
            className="rounded-lg border border-line px-3 py-1 text-slate-200 disabled:opacity-40">
            ‹ Sebelumnya
          </button>
          <span className="text-muted">{page + 1} / {pages}</span>
          <button disabled={page >= pages - 1} onClick={() => setPage(page + 1)}
            className="rounded-lg border border-line px-3 py-1 text-slate-200 disabled:opacity-40">
            Berikutnya ›
          </button>
        </div>
      )}
    </div>
  );
}
