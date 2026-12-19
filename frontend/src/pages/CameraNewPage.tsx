import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { CameraForm, emptyForm, toInput, type CameraFormState } from "../components/CameraForm";
import { TestReportView } from "../components/TestReportView";
import { Alert, Button } from "../components/ui";
import { api, type Brand, type Camera, type TestReport } from "../services/api";

const STEPS = ["Merek", "Koneksi", "Uji kompatibilitas", "Aktifkan"];

const BRANDS: { id: Brand; label: string; tips: string[] }[] = [
  {
    id: "tplink",
    label: "TP-Link / Tapo",
    tips: [
      "Di aplikasi Tapo: Kamera → Pengaturan → Pengaturan Lanjutan → Akun Kamera. Buat username & password khusus kamera.",
      "Pilih RTSP langsung (path /stream1 & /stream2) atau ONVIF port 2020.",
      "Bila model Anda tidak punya Akun Kamera, pilih Protokol Tapo dengan password akun cloud TP-Link.",
    ],
  },
  {
    id: "bardi",
    label: "Bardi",
    tips: [
      "Sebagian model Bardi mendukung ONVIF/RTSP — cek menu pengaturan di aplikasi Bardi/Smart Life atau manualnya.",
      "Coba ONVIF dulu (port kosong = dicari otomatis). Uji akan memberi tahu bila port RTSP/ONVIF tertutup.",
      "Bila tidak ada RTSP/ONVIF, pilih Tuya / Smart Life: butuh internet dan akun cloud Tuya (lihat docs/CAMERAS.md).",
    ],
  },
  {
    id: "other",
    label: "Merek lain",
    tips: ["Gunakan RTSP atau ONVIF. Path main/sub stream bisa diisi manual bila tidak ditemukan otomatis."],
  },
];

export function CameraNewPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<CameraFormState>(() => emptyForm("tplink"));
  const [camera, setCamera] = useState<Camera | null>(null);
  const [report, setReport] = useState<TestReport | null>(null);
  const [busy, setBusy] = useState<"" | "save" | "test" | "activate">("");
  const [error, setError] = useState<string | null>(null);
  const [activateMsg, setActivateMsg] = useState<string | null>(null);

  const brand = BRANDS.find((b) => b.id === form.brand) ?? BRANDS[2];

  async function saveAndTest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy("save");
    try {
      const saved = camera
        ? (await api.updateCamera(camera.id, toInput(form, true))).camera
        : await api.createCamera(toInput(form, false));
      setCamera(saved);
      setReport(null);
      setStep(2);
      setBusy("test");
      const result = await api.testCamera(saved.id);
      setCamera(result.camera);
      setReport(result.report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan kamera");
    } finally {
      setBusy("");
    }
  }

  async function retest() {
    if (!camera) return;
    setError(null);
    setBusy("test");
    setReport(null);
    try {
      const result = await api.testCamera(camera.id);
      setCamera(result.camera);
      setReport(result.report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Uji gagal dijalankan");
    } finally {
      setBusy("");
    }
  }

  async function activate() {
    if (!camera) return;
    setError(null);
    setBusy("activate");
    try {
      const result = await api.activateCamera(camera.id);
      setCamera(result.camera);
      setActivateMsg(result.frigate?.message ?? null);
      setStep(3);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Aktivasi gagal");
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <ol className="flex gap-1.5" aria-label="Langkah">
        {STEPS.map((label, i) => (
          <li key={label} className="flex-1">
            <div className={`h-1.5 rounded-full ${i <= step ? "bg-primary" : "bg-navy-800"}`} />
            <span className={`mt-1.5 hidden text-xs sm:block ${i === step ? "text-white" : "text-muted"}`}>
              {i + 1}. {label}
            </span>
          </li>
        ))}
      </ol>
      <h2 className="text-lg font-semibold text-white sm:hidden">{step + 1}. {STEPS[step]}</h2>

      {error && <Alert tone="error">{error}</Alert>}

      {step === 0 && (
        <div className="space-y-4 rounded-xl border border-line bg-card p-5">
          <p className="text-sm text-slate-300">Pilih merek kamera. Kami tidak menganggap kamera pasti mendukung RTSP — wizard akan mengujinya dulu.</p>
          <div className="grid gap-2 sm:grid-cols-3">
            {BRANDS.map((b) => (
              <button key={b.id} type="button" onClick={() => setForm(emptyForm(b.id))}
                aria-pressed={form.brand === b.id}
                className={`rounded-lg border p-3 text-left text-sm font-medium ${
                  form.brand === b.id ? "border-primary bg-primary/10 text-white" : "border-line text-slate-300 hover:bg-card-hover"
                }`}>
                {b.label}
              </button>
            ))}
          </div>
          <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted">
            {brand.tips.map((t) => <li key={t}>{t}</li>)}
          </ul>
          <div className="flex justify-between">
            <Link to="/cameras" className="rounded-lg px-3.5 py-2 text-sm text-slate-300 hover:text-white">Batal</Link>
            <Button onClick={() => setStep(1)}>Lanjut</Button>
          </div>
        </div>
      )}

      {step === 1 && (
        <form onSubmit={saveAndTest} className="space-y-5 rounded-xl border border-line bg-card p-5">
          <CameraForm value={form} onChange={setForm} editing={camera !== null} hasCredentials={camera?.has_credentials} />
          <div className="flex justify-between gap-2">
            <Button type="button" variant="ghost" onClick={() => setStep(0)} disabled={camera !== null}>Kembali</Button>
            <Button type="submit" disabled={busy !== ""}>{busy === "save" ? "Menyimpan…" : "Simpan & uji"}</Button>
          </div>
          <p className="text-xs text-muted">Kamera disimpan sebagai draft dan belum direkam sampai lulus uji dan diaktifkan.</p>
        </form>
      )}

      {step === 2 && (
        <div className="space-y-4 rounded-xl border border-line bg-card p-5">
          {busy === "test" && (
            <div className="flex items-center gap-3 text-sm text-slate-300">
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
              Menguji kamera… (port, ONVIF, stream). Bisa sampai 1 menit.
            </div>
          )}
          {report && <TestReportView report={report} />}
          <div className="flex flex-wrap justify-between gap-2">
            <Button variant="secondary" onClick={() => setStep(1)} disabled={busy !== ""}>Ubah detail</Button>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={() => void retest()} disabled={busy !== ""}>Uji ulang</Button>
              <Button onClick={() => void activate()} disabled={busy !== "" || !report?.success}>
                {busy === "activate" ? "Mengaktifkan…" : "Aktifkan kamera"}
              </Button>
            </div>
          </div>
          {report && !report.success && (
            <p className="text-xs text-muted">Kamera tersimpan sebagai draft. Coba metode koneksi lain di "Ubah detail".</p>
          )}
        </div>
      )}

      {step === 3 && camera && (
        <div className="space-y-4 rounded-xl border border-line bg-card p-5">
          <Alert tone="success">{camera.name} aktif. Live view dan rekaman dimulai setelah Frigate memuat ulang konfigurasi (±30 detik).</Alert>
          {activateMsg && <p className="text-xs text-muted">Frigate: {activateMsg}</p>}
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => navigate("/live")}>Lihat live</Button>
            <Button variant="secondary" onClick={() => navigate(`/cameras/${camera.id}`)}>Detail kamera</Button>
            <Button variant="ghost" onClick={() => { setForm(emptyForm(form.brand)); setCamera(null); setReport(null); setStep(0); }}>
              Tambah kamera lain
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
