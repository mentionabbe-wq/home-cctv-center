import type { DetectCategory } from "../services/api";

export const LABEL_ID: Record<string, string> = {
  person: "Orang",
  car: "Mobil",
  motorcycle: "Motor",
  bicycle: "Sepeda",
  bus: "Bus",
  truck: "Truk",
  cat: "Kucing",
  dog: "Anjing",
  bird: "Burung",
};

export const CATEGORY_LABEL: Record<DetectCategory, string> = {
  person: "Orang",
  vehicle: "Kendaraan",
  animal: "Hewan",
};

export const CATEGORY_HINT: Record<DetectCategory, string> = {
  person: "Orang",
  vehicle: "Mobil, motor, sepeda, bus, truk",
  animal: "Kucing, anjing, burung",
};

export const CATEGORY_TONE: Record<DetectCategory | "other", string> = {
  person: "bg-primary/20 text-blue-200",
  vehicle: "bg-warning/20 text-warning",
  animal: "bg-online/20 text-online",
  other: "bg-slate-500/20 text-slate-300",
};

/** Untuk label di atas gambar: latar gelap pekat agar terbaca di gambar terang. */
export const CATEGORY_TEXT: Record<DetectCategory | "other", string> = {
  person: "text-blue-300",
  vehicle: "text-amber-300",
  animal: "text-emerald-300",
  other: "text-slate-200",
};

export function labelText(label: string): string {
  return LABEL_ID[label] ?? label;
}

export function durationText(start: number, end: number | null): string {
  if (end == null) return "berlangsung";
  const s = Math.max(0, Math.round(end - start));
  if (s < 60) return `${s} dtk`;
  const m = Math.floor(s / 60);
  return `${m} mnt ${s % 60} dtk`;
}
