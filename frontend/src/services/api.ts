// Klien API backend. Semua request ke path relatif /api (same-origin);
// cookie sesi (HttpOnly) ikut otomatis. Tidak ada kredensial kamera di frontend.

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

// Header wajib backend untuk request yang mengubah data (perlindungan CSRF).
const CSRF_HEADER = { "X-Requested-With": "cctv" };

type Listener = () => void;
const unauthorizedListeners = new Set<Listener>();

/** Dipanggil saat sesi habis (401) agar aplikasi kembali ke halaman login. */
export function onUnauthorized(fn: Listener): () => void {
  unauthorizedListeners.add(fn);
  return () => unauthorizedListeners.delete(fn);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(method !== "GET" ? CSRF_HEADER : {}),
    ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}),
    ...((init.headers as Record<string, string>) ?? {}),
  };
  const resp = await fetch(path, { ...init, method, credentials: "same-origin", headers });

  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* respons bukan JSON */
    }
    if (resp.status === 401 && !path.startsWith("/api/auth/login")) {
      unauthorizedListeners.forEach((fn) => fn());
    }
    throw new ApiError(resp.status, detail);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export interface ComponentStatus {
  ok: boolean;
  detail: string | null;
}

export interface Readiness {
  status: "ok" | "degraded";
  version: string;
  database: ComponentStatus;
  frigate: ComponentStatus;
  recordings_storage: ComponentStatus;
}

export type Role = "admin" | "operator" | "viewer";

export interface Me {
  id: number;
  username: string;
  role: Role;
  must_change_password: boolean;
}

export type CameraStatus = "draft" | "tested" | "active" | "disabled";
export type SourceType = "rtsp" | "onvif" | "tapo" | "tuya";
export type Brand = "tplink" | "bardi" | "other";
export type DetectCategory = "person" | "vehicle" | "animal";

export interface TestStep {
  key: string;
  label: string;
  ok: boolean | null;
  detail: string;
}

export interface TestReport {
  success: boolean;
  summary: string;
  steps: TestStep[];
  warnings: string[];
  streams: Record<"main" | "sub", { path: string | null; resolution: string | null; codec: string | null }>;
}

export interface Camera {
  id: number;
  slug: string;
  name: string;
  brand: Brand;
  model: string | null;
  host: string;
  source_type: SourceType;
  rtsp_port: number;
  onvif_port: number | null;
  main_path: string | null;
  sub_path: string | null;
  has_credentials: boolean;
  status: CameraStatus;
  record_enabled: boolean;
  detect_enabled: boolean;
  detect_objects: DetectCategory[];
  main_resolution: string | null;
  sub_resolution: string | null;
  main_codec: string | null;
  sub_codec: string | null;
  last_test_at: string | null;
  last_test_result: TestReport | null;
  streams: { main: string; sub: string | null };
  health: {
    online: boolean | null;
    last_online_at: string | null;
    last_change_at: string | null;
    fps: number | null;
    detail: string | null;
  };
  created_at: string;
  updated_at: string;
}

export interface TuyaParams {
  mode: "cloud" | "smart";
  host: string;
  device_id: string;
  uid?: string;
  client_id?: string;
  client_secret?: string;
  email?: string;
  password?: string;
}

export interface CameraInput {
  name?: string;
  brand?: Brand;
  model?: string | null;
  host?: string;
  source_type?: SourceType;
  rtsp_port?: number;
  onvif_port?: number | null;
  main_path?: string | null;
  sub_path?: string | null;
  username?: string;
  password?: string;
  tuya?: TuyaParams;
  record_enabled?: boolean;
  detect_enabled?: boolean;
  detect_objects?: DetectCategory[];
  clear_credentials?: boolean;
}

export interface ApplyResult {
  applied: boolean;
  method: string;
  message: string;
}

export interface CameraAction {
  camera: Camera;
  frigate: ApplyResult | null;
}

export interface SystemStatus {
  version: string;
  frigate: { reachable: boolean; version: string | null };
  cameras: { total: number; active: number; online: number; offline: number; draft: number; disabled: number };
  storage: {
    available: boolean;
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    used_percent: number;
    is_mount_point: boolean;
    same_device_as_data: boolean;
    level: "ok" | "warning" | "critical" | "unknown";
  };
  retention_days: number;
  thresholds: { warn: number; critical: number };
}

export interface ActivityItem {
  id: number;
  ts: string;
  action: string;
  target: string | null;
  username: string | null;
  success: boolean;
  camera_name: string | null;
}

export interface FrigateSummary {
  reachable: boolean;
  version?: string | null;
  uptime_seconds?: number | null;
  system_cpu_percent?: number | null;
  cameras?: {
    slug: string;
    name: string;
    camera_fps: number | null;
    process_fps: number | null;
    detection_fps: number | null;
    skipped_fps: number | null;
  }[];
  detectors?: { name: string; inference_speed_ms: number | null }[];
  gpus?: { name: string; gpu_percent: number | null; mem_percent: number | null }[];
}

export interface User {
  id: number;
  username: string;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  created_at: string | null;
}

export interface AuditEntry {
  id: number;
  ts: string;
  user_id: number | null;
  username: string | null;
  action: string;
  target: string | null;
  detail: unknown;
  ip_address: string | null;
  success: boolean;
}

export interface Backup {
  name: string;
  size_bytes: number;
  created_at: string;
}

export interface Segment {
  start: number;
  end: number;
  motion: number;
  objects: number;
}

export interface RecordingCameraStatus {
  camera_id: number;
  slug: string;
  name: string;
  status: CameraStatus;
  record_enabled: boolean;
  recording: boolean;
  last_segment_end: number | null;
  days: number | null;
  oldest_day: string | null;
  error: string | null;
}

export interface StorageInfo {
  disk: SystemStatus["storage"];
  retention_days: number;
  cameras: { slug: string; name: string; usage_bytes: number | null; daily_bytes: number | null }[];
  recordings_bytes: number | null;
  daily_bytes: number | null;
  needed_for_retention_bytes: number | null;
  days_until_full: number | null;
  retention_fits: boolean | null;
  max_retention_days: number | null;
  frigate_reachable: boolean;
  thresholds: { warn: number; critical: number };
}

export interface DetectionEvent {
  id: string;
  camera: string;
  camera_name: string;
  label: string;
  category: DetectCategory | "other";
  sub_label: string | null;
  score: number | null;
  start: number;
  end: number | null;
  zones: string[];
  has_snapshot: boolean;
  has_clip: boolean;
}

export interface MotionPeriod {
  start: number;
  end: number;
  motion: number;
  objects: number;
}

export interface SessionInfo {
  id: string;
  created_at: string;
  last_seen_at: string;
  ip_address: string | null;
  user_agent: string;
  current: boolean;
}

export interface SecurityCheck {
  id: string;
  level: "ok" | "warn" | "info";
  title: string;
  detail: string;
}

export interface SecurityStatus {
  access_path: "tailscale_https" | "tailscale" | "lan" | "unknown";
  checks: SecurityCheck[];
}

const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
const del = (path: string) => request<void>(path, { method: "DELETE" });

export const api = {
  readiness: () => request<Readiness>("/api/health/ready"),
  me: () => request<Me>("/api/auth/me"),
  login: (username: string, password: string) => post<Me>("/api/auth/login", { username, password }),
  logout: () => post<void>("/api/auth/logout"),
  changePassword: (current_password: string, new_password: string) =>
    post<void>("/api/auth/change-password", { current_password, new_password }),

  sessions: () => request<SessionInfo[]>("/api/auth/sessions"),
  revokeSession: (id: string) => del(`/api/auth/sessions/${id}`),
  revokeOtherSessions: () => post<void>("/api/auth/sessions/revoke-others"),
  securityStatus: () => request<SecurityStatus>("/api/system/security"),
  cameras: () => request<Camera[]>("/api/cameras"),
  camera: (id: number) => request<Camera>(`/api/cameras/${id}`),
  createCamera: (body: CameraInput) => post<Camera>("/api/cameras", body),
  updateCamera: (id: number, body: CameraInput) => patch<CameraAction>(`/api/cameras/${id}`, body),
  deleteCamera: (id: number) => del(`/api/cameras/${id}`),
  testCamera: (id: number) => post<{ camera: Camera; report: TestReport }>(`/api/cameras/${id}/test`),
  activateCamera: (id: number) => post<CameraAction>(`/api/cameras/${id}/activate`),
  disableCamera: (id: number) => post<CameraAction>(`/api/cameras/${id}/disable`),
  snapshotUrl: (id: number, h = 360) => `/api/cameras/${id}/snapshot?h=${h}`,

  segments: (id: number, after: number, before: number) =>
    request<Segment[]>(`/api/recordings/${id}/segments?after=${after}&before=${before}`),
  recordingDays: (id: number) => request<string[]>(`/api/recordings/${id}/days`),
  recordingStatus: () => request<{ retention_days: number; cameras: RecordingCameraStatus[] }>("/api/recordings/status"),
  clipUrl: (id: number, start: number, end: number) =>
    `/api/recordings/${id}/clip?start=${Math.floor(start)}&end=${Math.ceil(end)}`,
  vodUrl: (slug: string, start: number, end: number) =>
    `/vod/${slug}/start/${Math.floor(start)}/end/${Math.ceil(end)}/index.m3u8`,
  storage: () => request<StorageInfo>("/api/storage"),
  events: (q: { camera_id?: number; category?: string; after?: number; before?: number; limit?: number }) => {
    const p = new URLSearchParams();
    Object.entries(q).forEach(([k, v]) => v !== undefined && v !== "" && p.set(k, String(v)));
    return request<DetectionEvent[]>(`/api/events?${p}`);
  },
  motion: (cameraId: number, after: number, before: number) =>
    request<MotionPeriod[]>(`/api/events/motion?camera_id=${cameraId}&after=${after}&before=${before}`),
  eventThumbUrl: (id: string) => `/api/events/${encodeURIComponent(id)}/thumbnail`,
  eventSnapshotUrl: (id: string) => `/api/events/${encodeURIComponent(id)}/snapshot`,

  systemStatus: () => request<SystemStatus>("/api/system/status"),
  activity: (limit = 10) => request<ActivityItem[]>(`/api/system/activity?limit=${limit}`),
  frigateSummary: () => request<FrigateSummary>("/api/system/frigate"),

  users: () => request<User[]>("/api/users"),
  createUser: (body: { username: string; password: string; role: Role }) => post<User>("/api/users", body),
  updateUser: (id: number, body: { role?: Role; is_active?: boolean }) => patch<User>(`/api/users/${id}`, body),
  resetPassword: (id: number, new_password: string) =>
    post<void>(`/api/users/${id}/reset-password`, { new_password }),
  deleteUser: (id: number) => del(`/api/users/${id}`),
  audit: (limit: number, offset: number, action?: string) =>
    request<{ items: AuditEntry[]; total: number }>(
      `/api/audit?limit=${limit}&offset=${offset}${action ? `&action=${encodeURIComponent(action)}` : ""}`,
    ),
  backups: () => request<Backup[]>("/api/system/backups"),
  createBackup: () => post<{ name: string; size_bytes: number }>("/api/system/backups"),
  backupUrl: (name: string) => `/api/system/backups/${encodeURIComponent(name)}`,
};
