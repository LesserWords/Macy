function readCsrfCookie(): string {
  const match = document.cookie.match(/(?:^|;\s*)macy_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

/** Plain-language API error envelope (`engine/api/errors.py`). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly recoveryHint: string,
  ) {
    super(message);
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET" && method !== "HEAD") {
    const csrf = readCsrfCookie();
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  const resp = await fetch(path, { ...init, credentials: "include", headers });
  const data = (await resp.json()) as T & {
    code?: string;
    user_message?: string;
    recovery_hint?: string;
  };
  if (!resp.ok) {
    throw new ApiError(
      resp.status,
      data.code ?? "UNKNOWN",
      data.user_message || `Request failed (${resp.status})`,
      data.recovery_hint ?? "",
    );
  }
  return data;
}

/** Same-origin OAuth consent path from `?next=`, or null (H1-05, ADR-040). */
export function safeNext(search: string): string | null {
  const next = new URLSearchParams(search).get("next");
  return next && /^\/oauth\/consent\?request_id=[\w-]+$/.test(next) ? next : null;
}
