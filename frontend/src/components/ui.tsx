// Komponen form & tampilan kecil yang dipakai bersama.
import type { CameraStatus } from "../services/api";
import { StatusBadge } from "./StatusBadge";

export const inputClass =
  "w-full rounded-lg border border-line bg-navy-900 px-3 py-2 text-base text-white outline-none placeholder:text-slate-500 focus:border-primary sm:text-sm";

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <label className="block space-y-1.5">
      <span className="text-sm text-slate-300">{label}</span>
      {children}
      {hint && <span className="block text-xs text-muted">{hint}</span>}
    </label>
  );
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-primary text-white hover:bg-primary-hover",
    secondary: "border border-line bg-card text-slate-200 hover:bg-card-hover",
    danger: "bg-offline/90 text-white hover:bg-offline",
    ghost: "text-slate-300 hover:text-white",
  }[variant];
  return (
    <button
      {...props}
      className={`rounded-lg px-3.5 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
    />
  );
}

export function Alert({ tone, children }: { tone: "error" | "warning" | "success" | "info"; children: React.ReactNode }) {
  const styles = {
    error: "border-offline/40 bg-offline/10 text-offline",
    warning: "border-warning/40 bg-warning/10 text-warning",
    success: "border-online/40 bg-online/10 text-online",
    info: "border-primary/40 bg-primary/10 text-blue-200",
  }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-lg border px-3 py-2 text-sm ${styles}`}>
      {children}
    </div>
  );
}

const CAMERA_STATUS: Record<CameraStatus, { label: string; tone: "online" | "offline" | "warning" | "neutral" }> = {
  draft: { label: "Draft", tone: "neutral" },
  tested: { label: "Lulus uji", tone: "warning" },
  active: { label: "Aktif", tone: "online" },
  disabled: { label: "Nonaktif", tone: "offline" },
};

export function CameraStatusBadge({ status }: { status: CameraStatus }) {
  const s = CAMERA_STATUS[status];
  return <StatusBadge tone={s.tone}>{s.label}</StatusBadge>;
}

export function Toggle({
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  hint?: string;
  disabled?: boolean;
}) {
  return (
    <label className={`flex items-start justify-between gap-4 ${disabled ? "opacity-50" : ""}`}>
      <span>
        <span className="block text-sm text-slate-200">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors ${checked ? "bg-primary" : "bg-slate-600"}`}
      >
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${checked ? "left-5.5" : "left-0.5"}`} />
      </button>
    </label>
  );
}
