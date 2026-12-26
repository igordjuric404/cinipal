/** The one place that talks HTTP. Every error is an ApiError with a code of the REST envelope (api/errors.py). */

export type ErrorCode =
  | "conflict"
  | "internal"
  | "invalid_argument"
  | "not_found"
  | "payload_too_large"
  | "permission_denied"
  | "precondition_failed"
  | "resource_exhausted"
  | "unauthenticated"
  | "unavailable"
  | "unsupported_media_type";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: ErrorCode,
    message: string,
    readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export type Query = Record<string, string | number | undefined>;

export function csrfToken(): string {
  const found = document.cookie.split("; ").find((part) => part.startsWith("cinipal_csrf="));
  return found ? decodeURIComponent(found.slice("cinipal_csrf=".length)) : "";
}

async function request<T>(method: string, path: string, body?: unknown, query: Query = {}): Promise<T> {
  const url = new URL(path, window.location.origin);
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();

  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "unavailable", "Cinipal cannot be reached. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const parsed = await response.json().catch(() => null);
  if (!response.ok) {
    const error = parsed?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "internal",
      error?.message ?? `The request failed (${response.status}).`,
      error?.retry_after,
    );
  }
  return parsed as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  delete: <T>(path: string) => request<T>("DELETE", path),
};
