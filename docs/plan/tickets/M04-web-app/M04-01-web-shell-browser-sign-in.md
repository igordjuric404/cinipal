---
id: M04-01
title: Web app shell and browser sign-in (OIDC PKCE, secure cookies, CSRF)
epic: M04
priority: P0
status: done
size: M
depends_on: [M01-01]
reqs: [REQ-DEP-167, REQ-GOV-124, REQ-INT-277]
---

## Goal

Stand up the web app: a FastAPI backend serving a React + Vite frontend, with browser sign-in through OIDC using
PKCE and server-side sessions held in HTTPS-only, strict same-site cookies with CSRF protection. This is the first
item in the master epic because every other M04 ticket needs a signed-in browser session.

## Current state

- No web app exists. Only Slack channels, the connector HTTP API on `127.0.0.1:8070` (`connector/app/main.py`,
  `/healthz`, `/events`, `/test/slack-action`) and the stand-in on `127.0.0.1:8090` (`standin/app.py`).
- `docker-compose.yml` includes each folder's `compose.yml`; ports bind `127.0.0.1` with no auth (CLAUDE.md Architecture).
- Postgres and the `org_id` column are provided by M01 (State store). This ticket assumes M01 is merged.

## Scope

- New package `control/` (proposed path, see epic notes): FastAPI app factory `control/app.py`, routers under
  `control/api/`, settings read from env keys `CINIPAL_PUBLIC_URL`, `CINIPAL_OIDC_ISSUER`,
  `CINIPAL_OIDC_CLIENT_ID`, `CINIPAL_OIDC_CLIENT_SECRET` (optional, for confidential clients), `CINIPAL_SESSION_TTL_MIN`.
- Frontend `control/web/`: React + Vite, built into static files that FastAPI serves at `/`. Pages are empty
  shells here: sidebar with Investigations, Actions, Integrations, Settings; the routes come in later tickets.
- Compose service `web` in `control/compose.yml`, included from the root `docker-compose.yml`. It binds
  `127.0.0.1:3100` (new port; check it against the port list in CLAUDE.md).
- OIDC authorization-code flow with PKCE (S256), using **Authlib** (D25 — do not hand-build PKCE, `state`/`nonce`, code exchange, ID token verification, or refresh mechanics): `GET /auth/oidc/login` creates a row in `oidc_login_state`
  (`state`, `nonce`, `code_verifier`, `return_to`, `expires_at`, `org_id`); `GET /auth/oidc/callback` checks `state`,
  exchanges the code via Authlib, verifies the ID token (`iss`, `aud`, `nonce`, `exp`), and creates a web session. Keep Postgres sessions, revocation, Slack linking (M04-06), and the two roles (M04-02) in Cinipal. (Leave M04-04's already-landed hand-rolled MCP OAuth entry on `main` as-is.)
- Postgres tables: `oidc_login_state` (one row per login, deleted on use, expires after 10 min) and
  `web_sessions` (`id`, `org_id`, `user_id`, `token_hash`, `created_at`, `last_seen_at`, `expires_at`, `revoked_at`).
  The session token is random, stored only as a SHA-256 hash.
- Short-lived access: session `expires_at` is `CINIPAL_SESSION_TTL_MIN` (default 30 min idle, 12 h absolute).
  The browser never holds the OIDC access token. Refresh happens server-side, in the background, when the
  provider issued a refresh token.
- Cookie `cinipal_session`: `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`. Refused over plain HTTP except on
  `localhost` in dev, behind a single setting `CINIPAL_DEV_INSECURE_COOKIES=1` that the test compose sets.
- CSRF: a double-submit token in cookie `cinipal_csrf` (not HttpOnly) plus header `X-CSRF-Token`, checked on every
  `POST`, `PUT`, `PATCH`, `DELETE`. Missing or mismatched token gets 403.
- `POST /auth/logout` revokes the session row and clears both cookies.
- `GET /auth/me` returns the signed-in user, `org_id` and role (role field filled in by M04-02).
- Response headers from the app: `Content-Security-Policy` (self only), `Strict-Transport-Security` when
  `CINIPAL_PUBLIC_URL` is `https`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.
- Users created on first successful OIDC sign-in: minimal `users` table (`id`, `org_id`, `email`, `oidc_issuer`,
  `oidc_subject`, `status`, `created_at`). Full role model lands in M04-02.
- Sign-in is refused (403) when the organization has no sign-in provider enabled (see M04-04 for the MCP message).

## Acceptance criteria

- [ ] `GET /auth/oidc/login` redirects to the provider with `code_challenge_method=S256`, a fresh `state` and `nonce`; the `code_verifier` never leaves the server.
- [ ] A callback with an unknown, reused or expired `state` is rejected with 400 and creates no session.
- [ ] A callback whose ID token has a wrong `iss`, `aud`, `nonce` or an expired `exp` is rejected and creates no session.
- [ ] After sign-in the response sets `cinipal_session` with `Secure`, `HttpOnly`, `SameSite=Strict`; `cinipal_csrf` is set and not HttpOnly.
- [ ] A `POST` without `X-CSRF-Token`, or with a value that does not match the cookie, returns 403 and changes nothing.
- [ ] A session idle past `CINIPAL_SESSION_TTL_MIN` returns 401 on the next call.
- [ ] `POST /auth/logout` sets `revoked_at`; the same cookie then returns 401.
- [ ] Only the SHA-256 of the session token is stored; a database dump does not contain a usable token.
- [ ] Every session and login row carries `org_id`.
- [ ] Response headers listed above are present on `/` and on `/auth/me`.
- [ ] The web container's healthcheck (`GET /healthz`) passes in the compose stack, and `make up` waits for it.

## Tests

- Unit tests in `tests/` (fast, no network): PKCE challenge derivation, state and nonce handling, ID token claim checks
  with a locally generated key, cookie attribute builder, CSRF double-submit check, session TTL logic. Use an
  in-memory fake of the OIDC provider; no network.
- Unit tests for the header middleware and the 401/403 responses.
- New integration check, not in the locked `e2e/` folder: `control/tests/test_sign_in.py` against a local
  test OIDC provider in `tests/compose.yml`. Run through `make test`. Do not add it to `e2e/`.
- Lint: `make lint` (ruff) covers the new package.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-167 | Browser sessions shall use PKCE, HTTPS-only cookies with strict same-site policy, and CSRF protection on state-changing requests. | T |
| REQ-GOV-124 | Browser sign-in shall use OIDC with PKCE, short-lived access tokens refreshed in the background, HTTPS-only cookies and CSRF protection on state-changing requests. | T |
| REQ-INT-277 | Browser sign-in shall use OIDC with PKCE, short-lived access tokens and HTTPS-only cookies. | T |

## Notes

- Item priority is P0 for all three requirements. This is the P0 start of M4.
- Cross-epic: OIDC is the enterprise SSO path that M19 extends with SAML, SCIM and group mapping. This ticket only
  builds OIDC sign-in with one provider per organization.
- Question: Confirm the session lifetimes (30 min idle, 12 h absolute). The spec does not state token lifetimes **Default (applies unless the owner objects):** use them as proposed and record them as an assumption.
  (`docs/product/spec/07-governance-identity.md` line 680).
- Waits on decision D3 ([DECISIONS.md](../../DECISIONS.md)): Confirm the new `control/` package path and the port `127.0.0.1:3100`. The owner should agree this with M01 and M11.
- Browser sign-in does not replace Socket Mode for Slack. The connector keeps its own app token.
