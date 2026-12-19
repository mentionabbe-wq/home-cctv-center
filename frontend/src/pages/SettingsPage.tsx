import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { formatBytes, formatDateTime, relativeTime } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";
import { Alert, Button, Field, inputClass } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { api, type AuditEntry, type Backup, type Role, type User } from "../services/api";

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
        Berisi database (kamera, pengguna, audit) dan config Frigate. Backup otomatis tiap hari jam 03:00.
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
      {user.role === "admin" ? (
        <>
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
