import { formatBytes } from "../components/format";
import { SummaryCard, UsageBar } from "../components/SummaryCard";
import { Alert } from "../components/ui";
import { usePolling } from "../hooks/usePolling";
import { api } from "../services/api";

const days = (v: number | null) => (v == null ? "–" : v >= 365 ? "> 1 tahun" : `${Math.floor(v)} hari`);

export function StoragePage() {
  const { data: s, error, loading } = usePolling(api.storage, 60_000);
  if (loading && !s) return <p className="text-sm text-muted">Memuat…</p>;
  if (error) return <Alert tone="error">{error}</Alert>;
  if (!s) return null;
  const d = s.disk;

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      {!d.available && <Alert tone="error">Folder rekaman tidak terbaca. Cek HDD terpasang (RECORDINGS_DIR di .env).</Alert>}
      {d.level === "critical" && (
        <Alert tone="error">
          HDD {Math.round(d.used_percent)}% penuh. Bila penuh, Frigate menghapus rekaman TERTUA lebih awal dari retensi
          {" "}{s.retention_days} hari agar rekaman baru tetap tersimpan.
        </Alert>
      )}
      {d.level === "warning" && <Alert tone="warning">HDD {Math.round(d.used_percent)}% terisi — mulai hampir penuh.</Alert>}
      {s.retention_fits === false && (
        <Alert tone="warning">
          Kapasitas tidak cukup untuk {s.retention_days} hari rekaman (perlu ±{formatBytes(s.needed_for_retention_bytes)},
          muat ±{days(s.max_retention_days)}). Rekaman tertua akan terhapus sebelum {s.retention_days} hari. Pertimbangkan
          HDD lebih besar atau matikan rekaman kamera yang kurang penting.
        </Alert>
      )}
      {d.same_device_as_data && (
        <Alert tone="warning">Rekaman berada di disk yang sama dengan sistem/aplikasi. Disarankan HDD terpisah.</Alert>
      )}
      {!s.frigate_reachable && <Alert tone="warning">Frigate tidak terjangkau: pemakaian per kamera & perkiraan tidak tersedia.</Alert>}

      {d.available && (
        <section className="rounded-xl border border-line bg-card p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-200">HDD rekaman</h2>
            <span className="text-sm text-muted">
              {formatBytes(d.used_bytes)} / {formatBytes(d.total_bytes)} · sisa {formatBytes(d.free_bytes)}
            </span>
          </div>
          <UsageBar percent={d.used_percent} warn={s.thresholds.warn} critical={s.thresholds.critical} />
          <p className="mt-2 text-xs text-muted">
            Peringatan di {s.thresholds.warn}% dan {s.thresholds.critical}%.
            {d.is_mount_point ? " Terpasang sebagai disk tersendiri." : ""}
          </p>
        </section>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <SummaryCard label="Rekaman tersimpan" value={formatBytes(s.recordings_bytes)} />
        <SummaryCard label="Per hari (perkiraan)" value={formatBytes(s.daily_bytes)}
          hint="Dari bitrate rekaman terakhir" />
        <SummaryCard label="Sisa hari" value={days(s.days_until_full)}
          hint="Sampai HDD penuh, sebelum daur ulang" />
        <SummaryCard
          label={`Retensi ${s.retention_days} hari`}
          tone={s.retention_fits === false ? "warning" : s.retention_fits ? "online" : "default"}
          value={s.retention_fits == null ? "–" : s.retention_fits ? "Cukup" : "Tidak cukup"}
          hint={s.max_retention_days != null ? `Muat ±${days(s.max_retention_days)}` : undefined}
        />
      </div>

      <section className="rounded-xl border border-line bg-card p-5">
        <h2 className="mb-2 text-sm font-semibold text-slate-200">Per kamera</h2>
        {s.cameras.length === 0 ? (
          <p className="text-sm text-muted">Belum ada kamera aktif.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="py-2 pr-3 font-medium">Kamera</th>
                <th className="py-2 pr-3 font-medium">Terpakai</th>
                <th className="py-2 font-medium">Per hari</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {s.cameras.map((c) => (
                <tr key={c.slug}>
                  <td className="py-2 pr-3 text-slate-200">{c.name}</td>
                  <td className="py-2 pr-3 text-slate-300">{formatBytes(c.usage_bytes)}</td>
                  <td className="py-2 text-slate-300">{formatBytes(c.daily_bytes)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="mt-3 text-xs text-muted">
          Angka per kamera dari Frigate. Perkiraan berubah mengikuti bitrate (malam/siang, banyak gerakan). Rekaman kamera
          yang sudah dihapus dari aplikasi tetap dibersihkan Frigate sesuai retensi.
        </p>
      </section>
    </div>
  );
}
