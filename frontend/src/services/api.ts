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

export const api = {
  readiness: () => request<Readiness>("/api/health/ready"),
  me: () => request<Me>("/api/auth/me"),
  login: (username: string, password: string) => post<Me>("/api/auth/login", { username, password }),
  logout: () => post<void>("/api/auth/logout"),
  changePassword: (current_password: string, new_password: string) =>
    post<void>("/api/auth/change-password", { current_password, new_password }),
};
