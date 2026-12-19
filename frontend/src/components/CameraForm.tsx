// Form detail koneksi kamera — dipakai wizard (tambah) dan halaman detail (ubah).
// Password tidak pernah dikirim balik oleh backend; di mode ubah kolom kosong = tidak diubah.
import type { Brand, Camera, CameraInput, DetectCategory, SourceType } from "../services/api";
import { CATEGORY_HINT, CATEGORY_LABEL } from "./eventLabels";
import { Field, inputClass, Toggle } from "./ui";

export interface CameraFormState {
  name: string;
  brand: Brand;
  model: string;
  source_type: SourceType;
  host: string;
  rtsp_port: string;
  onvif_port: string;
  main_path: string;
  sub_path: string;
  username: string;
  password: string;
  tuya_mode: "cloud" | "smart";
  tuya_host: string;
  tuya_device_id: string;
  tuya_uid: string;
  tuya_client_id: string;
  tuya_client_secret: string;
  tuya_email: string;
  tuya_password: string;
  record_enabled: boolean;
  detect_enabled: boolean;
  detect_objects: DetectCategory[];
}

export const SOURCE_INFO: Record<SourceType, { label: string; hint: string }> = {
  rtsp: { label: "RTSP langsung", hint: "Kamera menyediakan URL RTSP (mis. Tapo: /stream1 & /stream2)." },
  onvif: { label: "ONVIF", hint: "Alamat stream dicari otomatis lewat ONVIF (port 2020 untuk Tapo)." },
  tapo: { label: "Protokol Tapo (go2rtc)", hint: "Tanpa RTSP: memakai password akun cloud TP-Link." },
  tuya: { label: "Tuya / Smart Life (go2rtc)", hint: "Untuk Bardi tanpa RTSP. Butuh internet & akun cloud Tuya." },
};

export function emptyForm(brand: Brand = "tplink"): CameraFormState {
  return {
    name: "",
    brand,
    model: "",
    source_type: brand === "bardi" ? "onvif" : "rtsp",
    host: "",
    rtsp_port: "554",
    onvif_port: brand === "tplink" ? "2020" : "",
    main_path: "",
    sub_path: "",
    username: "",
    password: "",
    tuya_mode: "cloud",
    tuya_host: "openapi.tuyaus.com",
    tuya_device_id: "",
    tuya_uid: "",
    tuya_client_id: "",
    tuya_client_secret: "",
    tuya_email: "",
    tuya_password: "",
    record_enabled: true,
    detect_enabled: false,
    detect_objects: ["person", "vehicle"],
  };
}

export function formFromCamera(c: Camera): CameraFormState {
  return {
    ...emptyForm(c.brand),
    name: c.name,
    brand: c.brand,
    model: c.model ?? "",
    source_type: c.source_type,
    host: c.host,
    rtsp_port: String(c.rtsp_port),
    onvif_port: c.onvif_port ? String(c.onvif_port) : "",
    main_path: c.main_path ?? "",
    sub_path: c.sub_path ?? "",
    record_enabled: c.record_enabled,
    detect_enabled: c.detect_enabled,
    detect_objects: c.detect_objects,
  };
}

const intOrNull = (v: string) => (v.trim() === "" ? null : Number(v));

/** Ubah state form menjadi body API. `editing`: kredensial kosong tidak dikirim (tetap). */
export function toInput(f: CameraFormState, editing: boolean): CameraInput {
  const body: CameraInput = {
    name: f.name.trim(),
    brand: f.brand,
    model: f.model.trim() || null,
    source_type: f.source_type,
    host: f.host.trim(),
    record_enabled: f.record_enabled,
    detect_enabled: f.detect_enabled,
    detect_objects: f.detect_objects.length ? f.detect_objects : ["person"],
  };
  if (f.source_type === "rtsp" || f.source_type === "onvif") {
    body.rtsp_port = Number(f.rtsp_port || 554);
    body.onvif_port = intOrNull(f.onvif_port);
    body.main_path = f.main_path.trim() || null;
    body.sub_path = f.sub_path.trim() || null;
  }
  if (f.source_type !== "tuya") {
    if (f.username.trim() || !editing) body.username = f.username.trim() || undefined;
    if (f.password || !editing) body.password = f.password || undefined;
  }
  if (f.source_type === "tuya") {
    const filled = f.tuya_device_id.trim() !== "";
    if (filled || !editing) {
      body.tuya = {
        mode: f.tuya_mode,
        host: f.tuya_host.trim(),
        device_id: f.tuya_device_id.trim(),
        ...(f.tuya_mode === "cloud"
          ? { uid: f.tuya_uid.trim(), client_id: f.tuya_client_id.trim(), client_secret: f.tuya_client_secret }
          : { email: f.tuya_email.trim(), password: f.tuya_password }),
      };
    }
  }
  return body;
}

interface Props {
  value: CameraFormState;
  onChange: (v: CameraFormState) => void;
  editing?: boolean;
  hasCredentials?: boolean;
}

export function CameraForm({ value: f, onChange, editing = false, hasCredentials = false }: Props) {
  const set = <K extends keyof CameraFormState>(k: K, v: CameraFormState[K]) => onChange({ ...f, [k]: v });
  const keepHint = editing && hasCredentials ? "Kosongkan bila tidak diubah (tersimpan terenkripsi)." : undefined;
  const isStream = f.source_type === "rtsp" || f.source_type === "onvif";

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nama kamera">
          <input className={inputClass} value={f.name} maxLength={80} required placeholder="Teras depan"
            onChange={(e) => set("name", e.target.value)} />
        </Field>
        <Field label="Model (opsional)" hint="Mis. Tapo C200 — membantu saat uji.">
          <input className={inputClass} value={f.model} maxLength={80}
            onChange={(e) => set("model", e.target.value)} />
        </Field>
      </div>

      <fieldset className="space-y-2">
        <legend className="mb-1.5 text-sm text-slate-300">Metode koneksi</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {(Object.keys(SOURCE_INFO) as SourceType[]).map((s) => (
            <label key={s}
              className={`flex cursor-pointer gap-2.5 rounded-lg border p-3 ${
                f.source_type === s ? "border-primary bg-primary/10" : "border-line hover:bg-card-hover"
              }`}>
              <input type="radio" name="source_type" className="mt-1 accent-[var(--color-primary)]"
                checked={f.source_type === s} onChange={() => set("source_type", s)} />
              <span>
                <span className="block text-sm font-medium text-slate-200">{SOURCE_INFO[s].label}</span>
                <span className="block text-xs text-muted">{SOURCE_INFO[s].hint}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <Field label="Alamat IP kamera" hint="IP di jaringan rumah, mis. 192.168.1.50. Sebaiknya dibuat tetap (DHCP reservation) di router.">
        <input className={inputClass} value={f.host} required inputMode="decimal" autoComplete="off"
          placeholder="192.168.1.50" onChange={(e) => set("host", e.target.value)} />
      </Field>

      {isStream && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Port RTSP">
            <input className={inputClass} value={f.rtsp_port} inputMode="numeric"
              onChange={(e) => set("rtsp_port", e.target.value.replace(/\D/g, ""))} />
          </Field>
          <Field label="Port ONVIF (opsional)" hint="Tapo: 2020. Kosong = coba 80, 2020, 8000.">
            <input className={inputClass} value={f.onvif_port} inputMode="numeric"
              onChange={(e) => set("onvif_port", e.target.value.replace(/\D/g, ""))} />
          </Field>
          <Field label="Path main stream (opsional)" hint="Kosong = dicari otomatis. Tapo: /stream1">
            <input className={inputClass} value={f.main_path} placeholder="/stream1" autoComplete="off"
              onChange={(e) => set("main_path", e.target.value)} />
          </Field>
          <Field label="Path sub stream (opsional)" hint="Resolusi rendah untuk live & deteksi. Tapo: /stream2">
            <input className={inputClass} value={f.sub_path} placeholder="/stream2" autoComplete="off"
              onChange={(e) => set("sub_path", e.target.value)} />
          </Field>
        </div>
      )}

      {f.source_type !== "tuya" && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={f.source_type === "tapo" ? "Username (kosongkan)" : "Username kamera"}
            hint={f.source_type === "tapo" ? undefined : "Tapo: \"Camera Account\" dari aplikasi Tapo, bukan email."}>
            <input className={inputClass} value={f.username} autoComplete="off" maxLength={64}
              disabled={f.source_type === "tapo"} onChange={(e) => set("username", e.target.value)} />
          </Field>
          <Field label={f.source_type === "tapo" ? "Password akun cloud TP-Link" : "Password kamera"} hint={keepHint}>
            <input className={inputClass} type="password" value={f.password} autoComplete="new-password" maxLength={128}
              onChange={(e) => set("password", e.target.value)} />
          </Field>
        </div>
      )}

      {f.source_type === "tuya" && (
        <div className="space-y-4 rounded-lg border border-line p-4">
          <p className="text-xs text-muted">
            Stream Tuya lewat server cloud: butuh internet, ada jeda, dan bisa berhenti bila Tuya mengubah layanannya.
            Rekaman tetap tersimpan lokal. {editing && hasCredentials && "Kosongkan Device ID bila parameter tidak diubah."}
          </p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Mode">
              <select className={inputClass} value={f.tuya_mode}
                onChange={(e) => set("tuya_mode", e.target.value as "cloud" | "smart")}>
                <option value="cloud">Cloud API (Tuya IoT Platform)</option>
                <option value="smart">Akun Smart Life (email)</option>
              </select>
            </Field>
            <Field label="Host API" hint={f.tuya_mode === "cloud" ? "mis. openapi.tuyaus.com / openapi-sg.iotbing.com" : "mis. protect-us.ismartlife.me"}>
              <input className={inputClass} value={f.tuya_host} autoComplete="off"
                onChange={(e) => set("tuya_host", e.target.value)} />
            </Field>
            <Field label="Device ID">
              <input className={inputClass} value={f.tuya_device_id} autoComplete="off"
                onChange={(e) => set("tuya_device_id", e.target.value)} />
            </Field>
            {f.tuya_mode === "cloud" ? (
              <>
                <Field label="UID">
                  <input className={inputClass} value={f.tuya_uid} autoComplete="off"
                    onChange={(e) => set("tuya_uid", e.target.value)} />
                </Field>
                <Field label="Client ID (Access ID)">
                  <input className={inputClass} value={f.tuya_client_id} autoComplete="off"
                    onChange={(e) => set("tuya_client_id", e.target.value)} />
                </Field>
                <Field label="Client Secret">
                  <input className={inputClass} type="password" value={f.tuya_client_secret} autoComplete="new-password"
                    onChange={(e) => set("tuya_client_secret", e.target.value)} />
                </Field>
              </>
            ) : (
              <>
                <Field label="Email Smart Life">
                  <input className={inputClass} type="email" value={f.tuya_email} autoComplete="off"
                    onChange={(e) => set("tuya_email", e.target.value)} />
                </Field>
                <Field label="Password Smart Life">
                  <input className={inputClass} type="password" value={f.tuya_password} autoComplete="new-password"
                    onChange={(e) => set("tuya_password", e.target.value)} />
                </Field>
              </>
            )}
          </div>
        </div>
      )}

      <div className="space-y-3 rounded-lg border border-line p-4">
        <Toggle checked={f.record_enabled} onChange={(v) => set("record_enabled", v)}
          label="Rekam 24/7" hint="Main stream disimpan ke HDD tanpa transcoding." />
        <Toggle checked={f.detect_enabled} onChange={(v) => set("detect_enabled", v)}
          label="Deteksi AI" hint="OpenVINO pada sub stream, 5 fps. Hasilnya di menu Security Events." />
        {f.detect_enabled && (
          <fieldset className="flex flex-wrap gap-2 pl-0.5">
            <legend className="sr-only">Objek yang dideteksi</legend>
            {(Object.keys(CATEGORY_LABEL) as DetectCategory[]).map((cat) => {
              const on = f.detect_objects.includes(cat);
              return (
                <label key={cat} title={CATEGORY_HINT[cat]}
                  className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-sm ${
                    on ? "border-primary bg-primary/10 text-white" : "border-line text-slate-300"
                  }`}>
                  <input type="checkbox" className="accent-[var(--color-primary)]" checked={on}
                    onChange={() => {
                      const next = on ? f.detect_objects.filter((x) => x !== cat) : [...f.detect_objects, cat];
                      if (next.length) set("detect_objects", next);
                    }} />
                  {CATEGORY_LABEL[cat]}
                  <span className="hidden text-xs text-muted sm:inline">({CATEGORY_HINT[cat]})</span>
                </label>
              );
            })}
          </fieldset>
        )}
      </div>
    </div>
  );
}
