import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { formatBytes, formatDateTime, relativeTime } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";
import { Alert, Button, Field, inputClass } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { api, type AuditEntry, type Backup, type Role, type SecurityStatus, type SessionInfo, type User } from "../services/api";

const ROLE_LABEL: Record<Role, string> = { admin: "Admin", operator: "Operator", viewer: "Viewer" };
const ROLE_HINT: Record<Role, string> = {
  admin: "Semua akses, termasuk pengguna, audit log & backup",
  operator: "Kelola & uji kamera, lihat live",
  viewer: "Hanya melihat live & status",
};

function Section({ title, children, action }: { title: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-card p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-200">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function errMsg(err: unknown) {
  return err instanceof Error ? err.message : "Gagal";
}

// ---------------------------------------------------------------- Pengguna
function UsersSection({ me }: { me: number }) {
  const [users, setUsers] = useState<User[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [nu, setNu] = useState({ username: "", password: "", role: "viewer" as Role });

  const load = useCallback(() => {
    api.users().then(setUsers).catch((e) => setError(errMsg(e)));
  }, []);
  useEffect(load, [load]);

  async function act(fn: () => Promise<unknown>, ok: string) {
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(ok);
      load();
    } catch (e) {
      setError(errMsg(e));
    }
  }

  return (
    <Section title="Pengguna" action={!adding && <Button variant="secondary" onClick={() => setAdding(true)}>+ Tambah pengguna</Button>}>
      {error && <div className="mb-3"><Alert tone="error">{error}</Alert></div>}
      {notice && <div className="mb-3"><Alert tone="success">{notice}</Alert></div>}

      {adding && (
        <form
          className="mb-4 grid gap-3 rounded-lg border border-line p-4 sm:grid-cols-3"
          onSubmit={(e) => {
            e.preventDefault();
            void act(async () => {
              await api.createUser(nu);
              setAdding(false);
              setNu({ username: "", password: "", role: "viewer" });
            }, "Pengguna dibuat. Ia wajib mengganti password saat login pertama.");
          }}
        >
          <Field label="Username" hint="3–32 huruf kecil/angka/._-">
            <input className={inputClass} value={nu.username} required autoComplete="off"
              onChange={(e) => setNu({ ...nu, username: e.target.value.toLowerCase() })} />
          </Field>
          <Field label="Password awal" hint="Min. 10 karakter">
            <input className={inputClass} type="password" value={nu.password} required minLength={10} autoComplete="new-password"
              onChange={(e) => setNu({ ...nu, password: e.target.value })} />
          </Field>
          <Field label="Peran" hint={ROLE_HINT[nu.role]}>
            <select className={inputClass} value={nu.role} onChange={(e) => setNu({ ...nu, role: e.target.value as Role })}>
              {(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
            </select>
          </Field>
          <div className="flex justify-end gap-2 sm:col-span-3">
            <Button type="button" variant="ghost" onClick={() => setAdding(false)}>Batal</Button>
            <Button type="submit">Simpan</Button>
          </div>
        </form>
      )}

      <ul className="divide-y divide-line">
        {(users ?? []).map((u) => (
          <li key={u.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-white">{u.username}</span>
                {u.id === me && <span className="text-xs text-muted">(Anda)</span>}
                {!u.is_active && <StatusBadge tone="offline">Nonaktif</StatusBadge>}
                {u.must_change_password && <StatusBadge tone="warning">Wajib ganti password</StatusBadge>}
              </div>
              <div className="text-xs text-muted">Login terakhir: {relativeTime(u.last_login_at)}</div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label={`Peran ${u.username}`}
                className="rounded-lg border border-line bg-navy-900 px-2 py-1.5 text-sm text-white"
                value={u.role}
                disabled={u.id === me}
                onChange={(e) => void act(() => api.updateUser(u.id, { role: e.target.value as Role }), `Peran ${u.username} diubah.`)}
              >
                {(Object.keys(ROLE_LABEL) as Role[]).map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
              </select>
              {u.id !== me && (
                <>
                  <Button variant="secondary" className="!py-1.5"
                    onClick={() => void act(() => api.updateUser(u.id, { is_active: !u.is_active }),
                      u.is_active ? `${u.username} dinonaktifkan (sesinya dicabut).` : `${u.username} diaktifkan.`)}>
                    {u.is_active ? "Nonaktifkan" : "Aktifkan"}
                  </Button>
                  <Button variant="secondary" className="!py-1.5"
                    onClick={() => {
                      const pw = window.prompt(`Password baru untuk ${u.username} (min. 10 karakter). Ia wajib menggantinya saat login.`);
                      if (pw) void act(() => api.resetPassword(u.id, pw), `Password ${u.username} direset.`);
                    }}>
                    Reset password
                  </Button>
                  <Button variant="ghost" className="!py-1.5 text-offline hover:!text-offline"
                    onClick={() => window.confirm(`Hapus pengguna ${u.username}?`) &&
                      void act(() => api.deleteUser(u.id), `${u.username} dihapus.`)}>
                    Hapus
                  </Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}

// ---------------------------------------------------------------- Audit log
const AUDIT_FILTERS = [
  { value: "", label: "Semua" },
  { value: "auth.", label: "Login" },
  { value: "user.", label: "Pengguna" },
  { value: "camera.", label: "Kamera" },
  { value: "backup.", label: "Backup" },
  { value: "frigate.", label: "Frigate" },
];
const PAGE = 20;

function AuditSection() {
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState<{ items: AuditEntry[]; total: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.audit(PAGE, page * PAGE, filter || undefined).then(setData).catch((e) => setError(errMsg(e)));
  }, [filter, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE)) : 1;

  return (
    <Section
      title="Audit log"
      action={
        <select aria-label="Filter audit" className="rounded-lg border border-line bg-navy-900 px-2 py-1.5 text-sm text-white"
          value={filter} onChange={(e) => { setFilter(e.target.value); setPage(0); }}>
          {AUDIT_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
        </select>
      }
    >
      {error && <Alert tone="error">{error}</Alert>}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem] text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-muted">
            <tr>
              <th className="py-2 pr-3 font-medium">Waktu</th>
              <th className="py-2 pr-3 font-medium">Aksi</th>
              <th className="py-2 pr-3 font-medium">Target</th>
              <th className="py-2 pr-3 font-medium">Pengguna</th>
              <th className="py-2 font-medium">IP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {(data?.items ?? []).map((a) => (
              <tr key={a.id}>
                <td className="whitespace-nowrap py-2 pr-3 text-slate-300">{formatDateTime(a.ts)}</td>
                <td className="py-2 pr-3">
                  <span className={a.success ? "text-slate-200" : "text-offline"}>{a.action}</span>
                  {!a.success && <span className="ml-1 text-xs text-offline">(gagal)</span>}
                </td>
                <td className="py-2 pr-3 text-slate-300">{a.target ?? "–"}</td>
                <td className="py-2 pr-3 text-slate-300">{a.username ?? "sistem"}</td>
                <td className="py-2 text-muted">{a.ip_address ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && data.total > PAGE && (
        <div className="mt-3 flex items-center justify-end gap-2 text-sm">
          <Button variant="secondary" className="!py-1" disabled={page === 0} onClick={() => setPage(page - 1)}>‹</Button>
          <span className="text-muted">{page + 1} / {pages}</span>
          <Button variant="secondary" className="!py-1" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>›</Button>
        </div>
      )}
    </Section>
  );
}

// ---------------------------------------------------------------- Backup
/** Ringkas user-agent jadi "Safari · iPhone" dsb. */
function deviceName(ua: string): string {
  const os = /iPhone/.test(ua) ? "iPhone" : /iPad/.test(ua) ? "iPad" : /Android/.test(ua) ? "Android"
    : /Windows/.test(ua) ? "Windows" : /Mac OS X/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "Perangkat";
  const browser = /Edg\//.test(ua) ? "Edge" : /CriOS|Chrome\//.test(ua) ? "Chrome" : /FxiOS|Firefox\//.test(ua) ? "Firefox"
    : /Safari\//.test(ua) ? "Safari" : "Browser";
  return `${browser} · ${os}`;
}

function SessionsSection() {
  const [items, setItems] = useState<SessionInfo[] | null>(null);
  const [msg, setMsg] = useState<{ tone: "error" | "success"; text: string } | null>(null);
  const load = useCallback(() => {
    api.sessions().then(setItems).catch((e) => setMsg({ tone: "error", text: errMsg(e) }));
  }, []);
  useEffect(load, [load]);
  const others = (items ?? []).filter((s) => !s.current).length;

  return (
    <Section
      title="Perangkat yang sedang login"
      action={others > 0 && (
        <Button variant="secondary" onClick={() => {
          if (!window.confirm(`Keluarkan ${others} perangkat lain dari akun ini?`)) return;
          api.revokeOtherSessions()
            .then(() => { setMsg({ tone: "success", text: "Perangkat lain sudah dikeluarkan." }); load(); })
            .catch((e) => setMsg({ tone: "error", text: errMsg(e) }));
        }}>
          Keluarkan perangkat lain
        </Button>
      )}
    >
      <p className="mb-3 text-xs text-muted">HP hilang atau lupa logout di perangkat lain? Keluarkan dari sini.</p>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <ul className="divide-y divide-line">
        {(items ?? []).map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-3 py-2 text-sm">
            <span className="min-w-0">
              <span className="text-slate-200">{deviceName(s.user_agent)}</span>
              {s.current && <span className="ml-2 rounded bg-primary/20 px-1.5 py-0.5 text-[11px] text-blue-200">perangkat ini</span>}
              <span className="block text-xs text-muted">
                aktif {relativeTime(s.last_seen_at)}{s.ip_address ? ` · ${s.ip_address}` : ""} · login {formatDateTime(s.created_at)}
              </span>
            </span>
            {!s.current && (
              <button className="shrink-0 text-sm text-offline hover:underline" onClick={() => {
                api.revokeSession(s.id).then(load).catch((e) => setMsg({ tone: "error", text: errMsg(e) }));
              }}>
                Keluarkan
              </button>
            )}
          </li>
        ))}
      </ul>
    </Section>
  );
}

const ACCESS_LABEL: Record<SecurityStatus["access_path"], string> = {
  tailscale_https: "Tailscale + HTTPS (tailscale serve)",
  tailscale: "Tailscale (tanpa HTTPS)",
  lan: "Jaringan rumah (LAN)",
  unknown: "Tidak diketahui",
};
const LEVEL_STYLE = {
  ok: { dot: "bg-online", label: "Aman" },
  warn: { dot: "bg-warning", label: "Perlu tindakan" },
  info: { dot: "bg-slate-400", label: "Info" },
} as const;

function SecuritySection() {
  const [data, setData] = useState<SecurityStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.securityStatus().then(setData).catch((e) => setError(errMsg(e)));
  }, []);
  return (
    <Section title="Pemeriksaan keamanan">
      {error && <Alert tone="error">{error}</Alert>}
      {data && (
        <>
          <p className="mb-3 text-sm text-slate-300">
            Akses saat ini: <span className="font-medium text-white">{ACCESS_LABEL[data.access_path]}</span>
          </p>
          <ul className="space-y-2.5">
            {data.checks.map((c) => (
              <li key={c.id} className="flex gap-2.5 text-sm">
                <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${LEVEL_STYLE[c.level].dot}`}
                  aria-label={LEVEL_STYLE[c.level].label} />
                <span>
                  <span className="text-slate-200">{c.title}</span>
                  <span className="block text-xs text-muted">{c.detail}</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted">
            Port terbuka, izin file .env dan Tailscale Funnel diperiksa di server dengan
            <code className="mx-1 rounded bg-navy-900 px-1">scripts/security-check.sh</code>.
          </p>
        </>
      )}
    </Section>
  );
}

function BackupSection() {
  const [items, setItems] = useState<Backup[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api.backups().then(setItems).catch((e) => setError(errMsg(e)));
  }, []);
  useEffect(load, [load]);

  return (
    <Section
      title="Backup konfigurasi"
      action={
        <Button variant="secondary" disabled={busy} onClick={() => {
          setBusy(true);
          setError(null);
          api.createBackup().then(load).catch((e) => setError(errMsg(e))).finally(() => setBusy(false));
        }}>
          {busy ? "Membuat…" : "Buat backup sekarang"}
        </Button>
      }
    >
      <p className="mb-3 text-xs text-muted">
        Berisi database (kamera, pengguna, audit), config Frigate, dan kunci enkripsi password kamera —
        simpan di tempat aman. Backup otomatis tiap hari jam 03:00.
        Simpan salinannya di luar server. Rekaman video tidak termasuk.
      </p>
      {error && <Alert tone="error">{error}</Alert>}
      {items && items.length === 0 && <p className="text-sm text-muted">Belum ada backup.</p>}
      <ul className="divide-y divide-line">
        {(items ?? []).map((b) => (
          <li key={b.name} className="flex items-center justify-between gap-3 py-2 text-sm">
            <span className="min-w-0">
              <span className="block truncate text-slate-200">{b.name}</span>
              <span className="text-xs text-muted">{formatDateTime(b.created_at)} · {formatBytes(b.size_bytes)}</span>
            </span>
            <a href={api.backupUrl(b.name)} download className="shrink-0 text-primary hover:underline">Unduh</a>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <Section title="Akun saya">
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <span className="text-slate-300">
            Masuk sebagai <span className="font-medium text-white">{user.username}</span> · {ROLE_LABEL[user.role]}
          </span>
          <Link to="/change-password" className="rounded-lg border border-line px-3.5 py-2 text-slate-200 hover:bg-card-hover">
            Ganti password
          </Link>
        </div>
      </Section>
      <SessionsSection />
      {user.role === "admin" ? (
        <>
          <SecuritySection />
          <UsersSection me={user.id} />
          <BackupSection />
          <AuditSection />
        </>
      ) : (
        <p className="text-sm text-muted">Pengelolaan pengguna, audit log dan backup hanya untuk admin.</p>
      )}
    </div>
  );
}
