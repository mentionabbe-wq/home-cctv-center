// Klien API backend. Semua request ke path relatif /api (same-origin),
// cookie sesi ikut otomatis; tidak ada kredensial kamera di frontend.

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, {
    ...init,
    credentials: "same-origin",
    headers: { Accept: "application/json", ...(init?.headers ?? {}) },
  });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* respons bukan JSON */
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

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

export const api = {
  readiness: () => request<Readiness>("/api/health/ready"),
};
