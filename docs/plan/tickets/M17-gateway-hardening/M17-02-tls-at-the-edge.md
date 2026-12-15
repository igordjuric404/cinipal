---
id: M17-02
title: TLS at the edge (1.2 or later)
epic: M17
priority: P0
status: todo
size: M
depends_on: [M04-01]
reqs: [REQ-DEP-161]
---

## Goal

Put a TLS terminator in front of the web app and the gateway's public port, and accept TLS 1.2 or later on every public path.

## Current state

- HTTPS is used to Slack and to Claude (outbound). Internal links are plain `http` on loopback: Loki on `http://lgtm:3100`, Prometheus on `http://lgtm:9090`, Grafana on `http://lgtm:3000` (`connector/app/agent.py`, lines 19 to 21), and the connector on port 8070.
- Host ports bind to `127.0.0.1` only: 3000, 8080, 8090, 8070 (`CLAUDE.md`). There is no TLS terminator for the web app (M04 does not exist yet).

## Scope

- Reverse proxy service `edge` (Caddy or nginx, owner's choice recorded in `docs/deploy.md`) in its own compose file under `deploy/` (not `deploy/sim/`, which is locked). It terminates TLS for the web app (M04) and the gateway's public port.
- TLS minimum of 1.2 with modern ciphers, set in the proxy config.
- Outbound HTTP from the gateway: require TLS 1.2 or later on the client (`ssl.TLSVersion.TLSv1_2` minimum) and refuse plain http to any destination not on localhost.
- Certificates: from an ACME issuer or a customer CA path; the proxy reads them from a mounted secret, never from the repo.
- Local compose profile stays plain http on loopback, as today, and is marked as dev only.

## Acceptance criteria

- [ ] REQ-DEP-161: the proxy refuses TLS 1.0 and 1.1 and accepts 1.2 (test with `openssl s_client -tls1_1` fails, `-tls1_2` succeeds).
- [ ] REQ-DEP-161: the gateway's outbound client refuses a plain http destination that is not on localhost (unit test).
- [ ] Certificates are read from a mounted path; a test scans the repo for a private key and finds none.
- [ ] Dev compose profile is labelled as plain http and is not used by `make deploy` (test on the Makefile target).

## Tests

- Unit tests `tests/test_tls_profiles.py`: protocol minimum in the proxy config, outbound scheme check, no private key in repo.
- New live check `scripts/tls_check.py` (unlocked) runs `openssl s_client` against the proxy. Run by the owner on a host.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-161 | Resolve shall encrypt data in transit with TLS 1.2 or later between the customer environment, the Satellite and the Resolve cloud. | R |

## Notes

- Internal service links are M17-06, not this ticket.
- Question: which proxy? Caddy gives automatic certificates; nginx is more familiar to operators. The choice changes the config files only. **Default (applies unless the owner objects):** Caddy (automatic certificates).

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-163 | Traversal single-tenant and BYOC shall encrypt data in transit with TLS 1.3. | T |
