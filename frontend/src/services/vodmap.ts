// Pemetaan waktu video HLS <-> waktu jam dinding.
//
// Playlist VOD Frigate untuk rentang [start, end] menyambung semua segmen
// rekaman di rentang itu tanpa jeda: bagian tanpa rekaman (kamera offline)
// dilewati. Karena itu detik ke-N video belum tentu = start + N. Peta ini
// dibangun dari daftar segmen yang sama yang dipakai Frigate.

import type { Segment } from "./api";

export interface Piece {
  wallStart: number;
  wallEnd: number;
  videoStart: number;
}

export function buildPieces(segments: Segment[], winStart: number, winEnd: number): Piece[] {
  const pieces: Piece[] = [];
  let video = 0;
  for (const s of [...segments].sort((a, b) => a.start - b.start)) {
    const a = Math.max(s.start, winStart);
    const b = Math.min(s.end, winEnd);
    if (b <= a) continue;
    const last = pieces[pieces.length - 1];
    if (last && a < last.wallEnd) continue; // segmen tumpang tindih: abaikan
    pieces.push({ wallStart: a, wallEnd: b, videoStart: video });
    video += b - a;
  }
  return pieces;
}

/** Waktu jam dinding untuk posisi video (detik). */
export function wallAt(pieces: Piece[], videoTime: number): number | null {
  if (pieces.length === 0) return null;
  for (const p of pieces) {
    const len = p.wallEnd - p.wallStart;
    if (videoTime < p.videoStart + len) return p.wallStart + Math.max(0, videoTime - p.videoStart);
  }
  return pieces[pieces.length - 1].wallEnd;
}

/**
 * Posisi video untuk waktu jam dinding. Di celah tanpa rekaman: awal segmen
 * berikutnya, atau (backward=true, saat mundur) akhir segmen sebelumnya.
 */
export function videoAt(pieces: Piece[], wall: number, backward = false): number | null {
  for (let i = 0; i < pieces.length; i++) {
    const p = pieces[i];
    if (wall < p.wallStart) {
      const prev = pieces[i - 1];
      if (backward && prev) return Math.max(prev.videoStart, prev.videoStart + (prev.wallEnd - prev.wallStart) - 1);
      return p.videoStart;
    }
    if (wall < p.wallEnd) return p.videoStart + (wall - p.wallStart);
  }
  return null;
}

/** Gabungkan segmen yang bersambung (jeda < gap detik) untuk digambar di timeline. */
export function mergeSegments(segments: Segment[], gap = 2): { start: number; end: number; motion: boolean }[] {
  const out: { start: number; end: number; motion: boolean }[] = [];
  for (const s of [...segments].sort((a, b) => a.start - b.start)) {
    const motion = s.motion > 0 || s.objects > 0;
    const last = out[out.length - 1];
    if (last && s.start - last.end <= gap && last.motion === motion) {
      last.end = Math.max(last.end, s.end);
    } else {
      out.push({ start: s.start, end: s.end, motion });
    }
  }
  return out;
}

export function localDayStart(day: string): number {
  return new Date(`${day}T00:00:00`).getTime() / 1000;
}

export function toDayString(epoch: number): string {
  const d = new Date(epoch * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function clock(epoch: number | null, seconds = true): string {
  if (epoch == null) return "--:--";
  return new Date(epoch * 1000).toLocaleTimeString("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
    ...(seconds ? { second: "2-digit" } : {}),
    hour12: false,
  });
}
