import { useState } from "react";
import { Navigate, useNavigate } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { api } from "../services/api";

export function ChangePasswordPage() {
  const { user, refresh, logout } = useAuth();
  const navigate = useNavigate();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!user) return <Navigate to="/login" replace />;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (next !== confirm) {
      setError("Konfirmasi password tidak sama");
      return;
    }
    setBusy(true);
    try {
      await api.changePassword(current, next);
      await refresh();
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal mengganti password");
    } finally {
      setBusy(false);
    }
  }

  const field =
    "w-full rounded-lg border border-line bg-navy-900 px-3 py-2.5 text-base text-white outline-none focus:border-primary";

  return (
    <div className="flex min-h-full items-center justify-center px-4 py-10 pt-[calc(env(safe-area-inset-top)+2.5rem)]">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl border border-line bg-card p-6">
        <div>
          <h1 className="text-lg font-semibold text-white">Ganti password</h1>
          <p className="mt-1 text-sm text-muted">
            {user.must_change_password
              ? "Demi keamanan, ganti password awal sebelum memakai aplikasi."
              : `Akun: ${user.username}`}
          </p>
        </div>
        {error && (
          <div role="alert" className="rounded-lg border border-offline/40 bg-offline/10 px-3 py-2 text-sm text-offline">
            {error}
          </div>
        )}
        <label className="block space-y-1.5">
          <span className="text-sm text-slate-300">Password saat ini</span>
          <input type="password" autoComplete="current-password" required value={current}
            onChange={(e) => setCurrent(e.target.value)} className={field} />
        </label>
        <label className="block space-y-1.5">
          <span className="text-sm text-slate-300">Password baru</span>
          <input type="password" autoComplete="new-password" required minLength={10} maxLength={128}
            value={next} onChange={(e) => setNext(e.target.value)} className={field} />
          <span className="text-xs text-muted">Minimal 10 karakter, tidak memuat username.</span>
        </label>
        <label className="block space-y-1.5">
          <span className="text-sm text-slate-300">Ulangi password baru</span>
          <input type="password" autoComplete="new-password" required value={confirm}
            onChange={(e) => setConfirm(e.target.value)} className={field} />
        </label>
        <button type="submit" disabled={busy}
          className="w-full rounded-lg bg-primary py-2.5 font-medium text-white hover:bg-primary-hover disabled:opacity-60">
          {busy ? "Menyimpan…" : "Simpan password"}
        </button>
        <button type="button" onClick={() => void logout()}
          className="w-full text-sm text-muted hover:text-white">
          Keluar
        </button>
      </form>
    </div>
  );
}
