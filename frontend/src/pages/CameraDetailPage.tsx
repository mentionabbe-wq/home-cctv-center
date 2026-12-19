import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { CameraForm, formFromCamera, SOURCE_INFO, toInput, type CameraFormState } from "../components/CameraForm";
import { CATEGORY_LABEL } from "../components/eventLabels";
import { formatDateTime, relativeTime } from "../components/format";
import { TestReportView } from "../components/TestReportView";
import { Alert, Button, CameraStatusBadge } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { ApiError, api, type Camera, type TestReport } from "../services/api";

type Busy = "" | "save" | "test" | "activate" | "disable" | "delete";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 text-sm">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right text-slate-200">{children}</dd>
    </div>
  );
}

export function CameraDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canManage = user?.role === "admin" || user?.role === "operator";
  const [camera, setCamera] = useState<Camera | null>(null);
  const [form, setForm] = useState<CameraFormState | null>(null);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState<Busy>("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [report, setReport] = useState<TestReport | null>(null);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    api.camera(Number(id))
      .then((c) => {
        setCamera(c);
        setReport(c.last_test_result);
      })
      .catch((err) => (err instanceof ApiError && err.status === 404 ? setNotFound(true) : setError(String(err.message))));
  }, [id]);

  async function run(kind: Busy, fn: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal");
    } finally {
      setBusy("");
    }
  }

  if (notFound) return <p className="text-sm text-muted">Kamera tidak ditemukan. <Link to="/cameras" className="text-primary">Kembali</Link></p>;
  if (!camera) return <p className="text-sm text-muted">{error ?? "Memuat…"}</p>;

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    void run("save", async () => {
      const r = await api.updateCamera(camera.id, toInput(form, true));
      setCamera(r.camera);
      setEditing(false);
      setReport(r.camera.last_test_result);
      setNotice(r.camera.status === "draft" && camera.status !== "draft"
        ? "Detail koneksi berubah: kamera kembali ke draft. Uji ulang lalu aktifkan."
        : r.frigate ? `Tersimpan. Frigate: ${r.frigate.message}` : "Tersimpan.");
    });
  };

  const test = () => run("test", async () => {
    setReport(null);
    const r = await api.testCamera(camera.id);
    setCamera(r.camera);
    setReport(r.report);
  });
  const activate = () => run("activate", async () => {
    const r = await api.activateCamera(camera.id);
    setCamera(r.camera);
    setNotice(`Kamera aktif. ${r.frigate?.message ?? ""}`);
  });
  const disable = () => run("disable", async () => {
    if (!window.confirm(`Nonaktifkan ${camera.name}? Live view & rekaman baru berhenti; rekaman lama tetap ada.`)) return;
    const r = await api.disableCamera(camera.id);
    setCamera(r.camera);
    setNotice("Kamera dinonaktifkan. Rekaman lama tetap disimpan sesuai retensi.");
  });
  const remove = () => run("delete", async () => {
    if (!window.confirm(`Hapus ${camera.name}? Data kamera & kredensialnya dihapus. Rekaman yang ada TIDAK dihapus — dibersihkan otomatis sesuai retensi.`)) return;
    await api.deleteCamera(camera.id);
    navigate("/cameras");
  });

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link to="/cameras" className="text-sm text-muted hover:text-white">← Kamera</Link>
          <h2 className="text-lg font-semibold text-white">{camera.name}</h2>
          <CameraStatusBadge status={camera.status} />
        </div>
        {canManage && !editing && (
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={() => { setForm(formFromCamera(camera)); setEditing(true); }}>Ubah</Button>
            <Button variant="secondary" onClick={() => void test()} disabled={busy !== ""}>
              {busy === "test" ? "Menguji…" : "Uji koneksi"}
            </Button>
            {camera.status === "tested" && (
              <Button onClick={() => void activate()} disabled={busy !== ""}>{busy === "activate" ? "Mengaktifkan…" : "Aktifkan"}</Button>
            )}
            {camera.status === "active" && (
              <Button variant="secondary" onClick={() => void disable()} disabled={busy !== ""}>Nonaktifkan</Button>
            )}
          </div>
        )}
      </div>

      {error && <Alert tone="error">{error}</Alert>}
      {notice && <Alert tone="info">{notice}</Alert>}

      {editing && form ? (
        <form onSubmit={save} className="space-y-5 rounded-xl border border-line bg-card p-5">
          <CameraForm value={form} onChange={setForm} editing hasCredentials={camera.has_credentials} />
          <p className="text-xs text-muted">Mengubah IP, port, path, metode atau kredensial mengembalikan kamera ke draft (wajib uji ulang).</p>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setEditing(false)}>Batal</Button>
            <Button type="submit" disabled={busy !== ""}>{busy === "save" ? "Menyimpan…" : "Simpan"}</Button>
          </div>
        </form>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="rounded-xl border border-line bg-card p-5">
            <h3 className="mb-2 text-sm font-semibold text-slate-200">Informasi</h3>
            <dl className="divide-y divide-line">
              <Row label="Alamat IP">{camera.host}</Row>
              <Row label="Metode">{SOURCE_INFO[camera.source_type].label}</Row>
              {camera.model && <Row label="Model">{camera.model}</Row>}
              <Row label="Kredensial">{camera.has_credentials ? "Tersimpan (terenkripsi)" : "Tidak ada"}</Row>
              <Row label="Main stream">{camera.main_resolution ?? "–"} {camera.main_codec && `· ${camera.main_codec.toUpperCase()}`}</Row>
              <Row label="Sub stream">{camera.sub_resolution ?? "–"} {camera.sub_codec && `· ${camera.sub_codec.toUpperCase()}`}</Row>
              <Row label="Rekam 24/7">{camera.record_enabled ? "Ya" : "Tidak"}</Row>
              <Row label="Deteksi AI">
                {camera.detect_enabled
                  ? camera.detect_objects.map((o) => CATEGORY_LABEL[o]).join(", ")
                  : "Tidak"}
              </Row>
              {camera.status === "active" && (
                <Row label="Kondisi">
                  {camera.health.online ? <span className="text-online">Online</span>
                    : camera.health.online === false ? <span className="text-offline">Offline</span> : "Memeriksa"}
                  {" · "}aktif {relativeTime(camera.health.last_online_at)}
                </Row>
              )}
              <Row label="Ditambahkan">{formatDateTime(camera.created_at)}</Row>
            </dl>
          </section>
          <section className="rounded-xl border border-line bg-card p-5">
            <h3 className="mb-2 text-sm font-semibold text-slate-200">
              Hasil uji terakhir {camera.last_test_at && <span className="font-normal text-muted">· {relativeTime(camera.last_test_at)}</span>}
            </h3>
            {busy === "test" && <p className="text-sm text-slate-300">Menguji kamera… bisa sampai 1 menit.</p>}
            {report ? <TestReportView report={report} /> : busy !== "test" && <p className="text-sm text-muted">Belum pernah diuji.</p>}
          </section>
        </div>
      )}

      {canManage && !editing && (
        <section className="rounded-xl border border-offline/30 p-5">
          <h3 className="text-sm font-semibold text-offline">Hapus kamera</h3>
          <p className="mt-1 text-xs text-muted">Rekaman yang sudah ada tidak ikut dihapus; Frigate membersihkannya setelah masa retensi.</p>
          <Button variant="danger" className="mt-3" onClick={() => void remove()} disabled={busy !== ""}>Hapus kamera</Button>
        </section>
      )}
    </div>
  );
}
