type Tone = "default" | "online" | "offline" | "warning" | "primary";

const VALUE_TONE: Record<Tone, string> = {
  default: "text-white",
  online: "text-online",
  offline: "text-offline",
  warning: "text-warning",
  primary: "text-primary",
};

export function SummaryCard({
  label,
  value,
  hint,
  tone = "default",
  children,
}: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  tone?: Tone;
  children?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className={`mt-1.5 text-2xl font-semibold ${VALUE_TONE[tone]}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
      {children}
    </div>
  );
}

export function UsageBar({ percent, warn, critical }: { percent: number; warn: number; critical: number }) {
  const color = percent >= critical ? "bg-offline" : percent >= warn ? "bg-warning" : "bg-primary";
  return (
    <div className="mt-2 h-2 overflow-hidden rounded-full bg-navy-800" role="progressbar"
      aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}>
      <div className={`h-full ${color}`} style={{ width: `${Math.min(100, Math.max(0, percent))}%` }} />
    </div>
  );
}
