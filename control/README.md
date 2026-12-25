# control/: the web app

FastAPI on `127.0.0.1:3100`. It serves the React app (`control/web/`) and browser sign-in (`/auth/*`).

| Command | What you get |
|---|---|
| `make web-mock` | `http://localhost:3102`: the web app on mock data, live reload. No backend. |
| `make web-oidc-test` | `http://localhost:3100`: the built app, Postgres and a test sign-in provider. |
| `make test` / `make lint` | Python and Vitest tests / ruff and tsc. |

## Sign-in

OIDC authorization code with PKCE. Set the `CINIPAL_OIDC_*` keys in `.env` (`.env.example`) and register
`<CINIPAL_PUBLIC_URL>/auth/oidc/callback` at the provider.

- Sessions end after 30 minutes idle (`CINIPAL_SESSION_TTL_MIN`) or 12 hours in total. The database holds only the
  SHA-256 of the session token.
- Every `POST`, `PUT`, `PATCH` and `DELETE` needs the `cinipal_csrf` cookie value in `X-CSRF-Token`.
- With `CINIPAL_KEK_FILE` set and a refresh token from the provider, the server refreshes in the background and ends the
  session when the provider refuses. Without the key the refresh token is dropped. On Linux the file must be
  readable by user id 1000.
- `/auth/me` returns `role: null` and no permissions until M04-02, so Actions stays hidden in the real app.
- M04 migrations are numbered from `0401`, so they do not collide with other epics.

## Web app

| Folder in `control/web/src/` | Content |
|---|---|
| `app/` | Router, shell, page registry |
| `auth/` | Session hooks, sign-in page |
| `api/` | One file per area: types and calls. Screens call only these. |
| `pages/<name>/` | One folder per page |
| `ui/` | Shared parts and styles |
| `mocks/` | The mock API: `db.ts` (data), `handlers/` (routes) |

**Add a page:** create `pages/<name>/page.tsx` that exports `page` (`app/pages.ts`). It is routed and listed in the
sidebar without an edit to a shared file. Sub-routes go in `children`; `element` then renders an `<Outlet />`.

**Add an API call:** add the type and the function in `api/<area>.ts` and a route in `mocks/handlers/<area>.ts`.
`route()` applies the session, CSRF and permission checks and the REST error envelope.
The paths and shapes come from the M04 tickets; the ticket that builds the real endpoint keeps both sides the same.

**Test a screen:** `renderApp("/settings", "member")` renders the whole app on the same mock API.
`server.use(...)` overrides one route.

**Mock states:** add `?mock=slow`, `?mock=error` or `?mock=empty` to a page's URL. Mock sign-in offers an Admin and a
Member. Data resets on reload. A connection token that contains `bad` is refused.

The mock code is only in `--mode mock`. The image build fails if any of it reaches the production files.
