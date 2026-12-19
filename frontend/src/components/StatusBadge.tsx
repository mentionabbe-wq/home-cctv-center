type Tone = "online" | "offline" | "warning" | "neutral";

const TONES: Record<Tone, string> = {
  online: "bg-online/15 text-online ring-online/30",
  offline: "bg-offline/15 text-offline ring-offline/30",
  warning: "bg-warning/15 text-warning ring-warning/30",
  neutral: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
};

export function StatusBadge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {children}
    </span>
  );
}
