/** Typed client for /api/v1: session cookie, CSRF header, envelope unwrap, stable error codes. */

export interface PageMeta {
  page: number;
  page_size: number;
  total: number;
  pages: number;
}
export interface Page<T> {
  data: T[];
  meta: PageMeta;
}
export type Params = Record<string, string | number | boolean | null | undefined>;

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public fields: Record<string, string[]> = {},
    public requestId?: string,
    public retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const isApiError = (e: unknown): e is ApiError => e instanceof ApiError;
export const errorMessage = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";

const BASE = "/api/v1";
let csrfToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

/** The session provider registers what happens when the server says the session is gone. */
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}
/** Django rotates the token on login and logout. */
export function resetCsrf() {
  csrfToken = null;
}

export function wsPath(workspaceId: string, path = "") {
  const base = `/workspaces/${encodeURIComponent(workspaceId)}`;
  return path ? `${base}/${path.replace(/^\//, "")}` : base;
}

export function buildUrl(path: string, params?: Params) {
  const query = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== "") query.set(k, String(v));
  }
  const qs = query.toString();
  return `${BASE}${path}${qs ? `?${qs}` : ""}`;
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { credentials: "same-origin", ...init });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "network_error", "Cannot reach the server. Check your connection and try again.");
  }
}

async function getCsrf(): Promise<string> {
  if (!csrfToken) {
    const res = await send(`${BASE}/auth/csrf`, { headers: { Accept: "application/json" } });
    const body = (await res.json().catch(() => null)) as { data?: { csrf_token?: string } } | null;
    if (!res.ok || !body?.data?.csrf_token) {
      throw new ApiError(res.status, "csrf_unavailable", "Cannot reach the server. Try again shortly.");
    }
    csrfToken = body.data.csrf_token;
  }
  return csrfToken;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  params?: Params;
  /** Plain objects are sent as JSON; FormData is sent as is. */
  body?: unknown;
  signal?: AbortSignal;
}

async function toError(res: Response): Promise<ApiError> {
  const body = (await res.json().catch(() => null)) as {
    error?: { code?: string; message?: string; fields?: Record<string, unknown>; request_id?: string };
  } | null;
  const e = body?.error;
  const fields: Record<string, string[]> = {};
  for (const [k, v] of Object.entries(e?.fields ?? {})) {
    fields[k] = (Array.isArray(v) ? v : [v]).map((x) => (typeof x === "string" ? x : JSON.stringify(x)));
  }
  const retry = Number(res.headers.get("Retry-After")) || undefined;
  const fallback =
    res.status >= 500 ? "Something went wrong on our side. Try again." : "The request could not be completed.";
  return new ApiError(res.status, e?.code ?? "http_error", e?.message ?? fallback, fields, e?.request_id, retry);
}

async function raw(path: string, options: RequestOptions, retried = false): Promise<Response> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;
  if (method !== "GET") headers["X-CSRFToken"] = await getCsrf();
  if (options.body instanceof FormData) body = options.body;
  else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const res = await send(buildUrl(path, options.params), { method, headers, body, signal: options.signal });
  if (res.ok) return res;
  // Django's CSRF rejection is an HTML page (or "CSRF Failed"): refresh the token and retry once.
  if (res.status === 403 && method !== "GET" && !retried) {
    const text = await res.clone().text();
    if (text.includes("CSRF")) {
      resetCsrf();
      return raw(path, options, true);
    }
  }
  const error = await toError(res);
  const signingIn = /^\/auth\/(login|register|me)\b/.test(path);
  if (res.status === 401 && !signingIn) onUnauthorized?.();
  throw error;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await raw(path, options);
  if (res.status === 204) return undefined as T;
  const body = (await res.json()) as { data: T };
  return body.data;
}

export const api = {
  get: <T>(path: string, params?: Params, signal?: AbortSignal) => request<T>(path, { params, signal }),
  post: <T = void>(path: string, body?: unknown) => request<T>(path, { method: "POST", body }),
  patch: <T = void>(path: string, body?: unknown) => request<T>(path, { method: "PATCH", body }),
  put: <T = void>(path: string, body?: unknown) => request<T>(path, { method: "PUT", body }),
  delete: <T = void>(path: string, body?: unknown) => request<T>(path, { method: "DELETE", body }),
  /** Paginated endpoints: keeps meta. */
  list: async <T>(path: string, params?: Params, signal?: AbortSignal): Promise<Page<T>> => {
    const res = await raw(path, { params, signal });
    return (await res.json()) as Page<T>;
  },
  /** Saves a file response (CSV exports). */
  download: async (path: string, filename: string, params?: Params) => {
    const res = await raw(path, { params });
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};
