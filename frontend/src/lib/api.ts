/**
 * api.ts — thin fetch wrapper with typed responses, normalized errors,
 * and AbortController support.
 *
 * All requests go to relative `/api/v1/*` paths. The Next.js dev server
 * proxies these to the FastAPI backend via `rewrites()` in next.config.js,
 * so browser code is identical in dev and prod.
 */

import type {
  ApiError,
  ApiValidationError,
} from "@/types/api";

/** Base URL for all API calls — relative so it works in any deployment. */
const API_BASE = "/api/v1";

/** Error thrown for any non-2xx API response. */
export class ApiRequestError extends Error {
  readonly status: number;
  readonly validation?: ApiValidationError["detail"];
  readonly body: unknown;

  constructor(
    message: string,
    status: number,
    body: unknown,
    validation?: ApiValidationError["detail"],
  ) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.body = body;
    this.validation = validation;
  }
}

/** Build a URLSearchParams from a loose record of query params. */
function buildParams(
  params?: Record<string, string | number | boolean | undefined | null>,
): URLSearchParams | undefined {
  if (!params) return undefined;
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null) continue;
    sp.set(k, String(v));
  }
  return sp.size === 0 ? undefined : sp;
}

/** Parse a non-2xx response into an ApiRequestError. */
async function parseError(
  res: Response,
  fallbackMsg: string,
): Promise<ApiRequestError> {
  let body: unknown = null;
  let message = fallbackMsg;
  let validation: ApiValidationError["detail"] | undefined;
  try {
    body = await res.json();
    if (body && typeof body === "object") {
      const b = body as ApiError | ApiValidationError;
      if ("detail" in b) {
        if (Array.isArray(b.detail)) {
          validation = b.detail as ApiValidationError["detail"];
          message = validation
            .map((e) => `${e.loc.join(".")}: ${e.msg}`)
            .join("; ");
        } else if (typeof b.detail === "string") {
          message = b.detail;
        }
      }
    }
  } catch {
    // Response had no JSON body — keep the fallback message.
  }
  return new ApiRequestError(message, res.status, body, validation);
}

async function request<T>(
  method: "GET" | "POST" | "PATCH" | "PUT" | "DELETE",
  path: string,
  options?: {
    params?: Record<string, string | number | boolean | undefined | null>;
    body?: unknown;
    signal?: AbortSignal;
  },
): Promise<T> {
  const sp = buildParams(options?.params);
  const url = `${API_BASE}${path}${sp ? `?${sp.toString()}` : ""}`;

  const init: RequestInit = {
    method,
    headers: { "Content-Type": "application/json" },
    signal: options?.signal,
  };
  if (options?.body !== undefined) {
    init.body = JSON.stringify(options.body);
  }

  const res = await fetch(url, init);
  if (!res.ok) {
    throw await parseError(res, `${method} ${path} failed: ${res.status}`);
  }

  // 204 No Content — return null for callers that expect a body.
  if (res.status === 204) return null as T;
  return (await res.json()) as T;
}

/**
 * GET helper. Returns parsed JSON typed as T, or null on 404.
 *
 * Pass `nullSafe404: true` (default) to swallow 404s as null instead of
 * throwing. Set `nullSafe404: false` to throw on 404.
 */
export async function apiGet<T>(
  path: string,
  params?: Record<string, string | number | boolean | undefined | null>,
  options?: { signal?: AbortSignal; nullSafe404?: boolean },
): Promise<T | null> {
  const nullSafe = options?.nullSafe404 ?? true;
  try {
    return await request<T>("GET", path, { params, signal: options?.signal });
  } catch (err) {
    if (
      nullSafe &&
      err instanceof ApiRequestError &&
      err.status === 404
    ) {
      return null;
    }
    throw err;
  }
}

/** POST helper — sends a JSON body, returns the parsed response. */
export async function apiPost<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal },
): Promise<T> {
  return request<T>("POST", path, { body, signal: options?.signal });
}

/** PATCH helper — partial update; returns the parsed response. */
export async function apiPatch<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal },
): Promise<T> {
  return request<T>("PATCH", path, { body, signal: options?.signal });
}

/** PUT helper — full replace; returns the parsed response. */
export async function apiPut<T>(
  path: string,
  body?: unknown,
  options?: { signal?: AbortSignal },
): Promise<T> {
  return request<T>("PUT", path, { body, signal: options?.signal });
}

/** DELETE helper — returns null on success. */
export async function apiDelete<T = null>(
  path: string,
  options?: { signal?: AbortSignal },
): Promise<T> {
  return request<T>("DELETE", path, { signal: options?.signal });
}
