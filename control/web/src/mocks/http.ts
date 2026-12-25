import { delay, http, HttpResponse, type HttpHandler } from "msw";
import type { Permission } from "../api/auth";
import { ApiError, csrfToken, type ErrorCode, type Page } from "../api/client";
import { type Account, currentAccount } from "./accounts";

type Method = "get" | "post" | "put";

interface Call {
  /** The signed-in account. */
  me: Account;
  params: Record<string, string>;
  query: URLSearchParams;
  body: <T>() => Promise<T>;
}

interface Options {
  permission?: Permission;
  status?: number;
}

/** Add ?mock=slow, ?mock=error or ?mock=empty to a page's URL to see that state. */
type Scenario = "slow" | "error" | "empty";
const scenario = () => new URLSearchParams(window.location.search).get("mock") as Scenario | null;

export const errorResponse = (status: number, code: ErrorCode, message: string) =>
  HttpResponse.json({ error: { code, message } }, { status });

export const notFound = (what: string) => new ApiError(404, "not_found", `This ${what} does not exist.`);
export const invalid = (message: string, status = 400) => new ApiError(status, "invalid_argument", message);

/** One mock route with the checks every real route has: session, CSRF token, permission, error envelope. */
export function route(method: Method, path: string, options: Options, answer: (call: Call) => unknown): HttpHandler {
  return http[method](path, async ({ request, params }) => {
    const state = scenario();
    await delay(state === "slow" ? 3000 : undefined);
    if (method !== "get" && (!csrfToken() || request.headers.get("X-CSRF-Token") !== csrfToken())) {
      return errorResponse(403, "permission_denied", "The CSRF token is missing or wrong.");
    }
    const me = currentAccount();
    if (!me) return errorResponse(401, "unauthenticated", "Sign in to continue.");
    if (options.permission && !me.permissions.includes(options.permission)) {
      return errorResponse(403, "permission_denied", "You do not have access to this.");
    }
    if (state === "error") return errorResponse(500, "internal", "internal error");
    try {
      const result = await answer({
        me,
        params: params as Record<string, string>,
        query: new URL(request.url).searchParams,
        body: async <T>() => (await request.json()) as T,
      });
      if (result instanceof Response) return result;
      if (state === "empty" && isPage(result)) return HttpResponse.json({ items: [], next_cursor: null });
      return HttpResponse.json(result as object, { status: options.status ?? 200 });
    } catch (error) {
      if (error instanceof ApiError) return errorResponse(error.status, error.code, error.message);
      throw error;
    }
  });
}

const isPage = (value: unknown): value is Page<unknown> =>
  typeof value === "object" && value !== null && Array.isArray((value as Page<unknown>).items);

export function paged<T extends { id: string }>(rows: T[], query: URLSearchParams, defaultLimit = 50): Page<T> {
  const cursor = query.get("cursor");
  const limit = Number(query.get("limit") ?? defaultLimit);
  const start = cursor ? rows.findIndex((row) => row.id === cursor) + 1 : 0;
  const items = rows.slice(start, start + limit);
  return { items, next_cursor: start + limit < rows.length ? items.at(-1)!.id : null };
}

export const all = <T>(items: T[]): Page<T> => ({ items, next_cursor: null });

export function find<T extends { id: string }>(rows: T[], id: string | undefined, what: string): T {
  const row = rows.find((candidate) => candidate.id === id);
  if (!row) throw notFound(what);
  return row;
}
