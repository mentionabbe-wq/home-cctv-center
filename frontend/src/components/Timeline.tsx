import { useMemo, useRef } from "react";
import type { Segment } from "../services/api";
import { clock, mergeSegments } from "../services/vodmap";

interface Props {
  from: number;
  to: number;
  segments: Segment[];
  cursor: number | null;
  /** Jarak label waktu (detik). */
  tickEvery: number;
  onSeek: (wall: number) => void;
  label: string;
  /** Rentang yang disorot (mis. jam yang sedang dibuka). */
  highlight?: { from: number; to: number } | null;
}

export function Timeline({ from, to, segments, cursor, tickEvery, onSeek, label, highlight }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const span = to - from;
  const blocks = useMemo(
    () => mergeSegments(segments).filter((b) => b.end > from && b.start < to),
    [segments, from, to],
  );
  const ticks = useMemo(() => {
    const out: number[] = [];
    for (let t = from; t <= to + 1; t += tickEvery) out.push(t);
    return out;
  }, [from, to, tickEvery]);
  const pct = (t: number) => `${(Math.min(Math.max(t, from), to) - from) / span * 100}%`;

  function seekFromEvent(clientX: number) {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const ratio = Math.min(Math.max((clientX - r.left) / r.width, 0), 1);
    onSeek(from + ratio * span);
  }

  return (
    <div>
      <div
        ref={ref}
        role="slider"
        tabIndex={0}
        aria-label={label}
        aria-valuemin={from}
        aria-valuemax={to}
        aria-valuenow={cursor ?? from}
        aria-valuetext={clock(cursor)}
        onClick={(e) => seekFromEvent(e.clientX)}
        onKeyDown={(e) => {
          const step = span / 48;
          if (e.key === "ArrowRight") onSeek(Math.min(to, (cursor ?? from) + step));
          if (e.key === "ArrowLeft") onSeek(Math.max(from, (cursor ?? from) - step));
        }}
        className="relative h-10 cursor-pointer touch-manipulation overflow-hidden rounded-lg border border-line bg-navy-900"
      >
        {highlight && (
          <div className="absolute inset-y-0 bg-primary/10"
            style={{ left: pct(highlight.from), width: `calc(${pct(highlight.to)} - ${pct(highlight.from)})` }} />
        )}
        {blocks.map((b) => (
          <div
            key={`${b.start}-${b.motion}`}
            className={`absolute inset-y-2 rounded-sm ${b.motion ? "bg-warning/80" : "bg-primary/60"}`}
            style={{ left: pct(b.start), width: `max(2px, calc(${pct(b.end)} - ${pct(b.start)}))` }}
          />
        ))}
        {cursor != null && cursor >= from && cursor <= to && (
          <div className="absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: pct(cursor) }} />
        )}
      </div>
      <div className="relative mt-1 h-4 text-[10px] text-muted">
        {ticks.map((t, i) => (
          <span key={t} className="absolute -translate-x-1/2"
            style={{ left: pct(t), display: i === ticks.length - 1 && ticks.length > 1 ? "none" : undefined }}>
            {clock(t, false)}
          </span>
        ))}
      </div>
    </div>
  );
}
