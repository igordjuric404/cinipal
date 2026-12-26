---
id: M17-04
title: Container hardening - non-root, no escalation, dropped capabilities
epic: M17
priority: P1
status: done
size: M
depends_on: []
reqs: [REQ-INT-021]
---

## Goal

Run every long-lived service and the per-turn agent as UID/GID 1000, with privilege escalation disabled and all Linux capabilities dropped, and record the one exception the connector needs.

## Current state

- `agent/Dockerfile` line 17 sets `USER agent` after root installs (line 26 `USER root`, line 35 `USER agent`). The agent image is already non-root at run time.
- `connector/Dockerfile` has no `USER` line and its comment says it runs as root so it can use the Docker socket ("Demo only").
- `demo/Dockerfile` and `standin/Dockerfile` have no `USER` line.
- No compose file sets `user:`, `cap_drop:`, `security_opt:` or `read_only:` (checked across `*/compose.yml` and `docker-compose.yml`).

## Scope

- Add `USER 1000:1000` to `demo/Dockerfile` and `standin/Dockerfile`, with writable paths on named volumes owned by 1000.
- Compose hardening on every service: `user: "1000:1000"`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, and `read_only: true` where the service writes only to volumes.
- Connector: the Docker socket is needed to start per-turn containers. Options are (a) add UID 1000 to the host docker group via `group_add` with the socket GID, which is still root-equivalent, or (b) move `docker run` into a separate runner service. This ticket implements (a) and records the exception; the runner split is QUESTION below.
- Agent: keep `USER agent`; add `cap_drop: [ALL]` and `no-new-privileges` in the `docker run` args in `connector/app/agent.py` (`docker_command`).
- Record the exception list in `docs/deploy.md` with the reason for each.

## Acceptance criteria

- [ ] REQ-INT-021: `docker inspect` on each service shows user 1000, `CapDrop` ALL and `no-new-privileges` (a live check script in `scripts/hardening_check.py`, unlocked).
- [ ] `docker_command` includes `--cap-drop=ALL` and `--security-opt=no-new-privileges` (unit test).
- [ ] No service runs as root except the connector, and the connector's exception is written in `docs/deploy.md` (test reads the doc).
- [ ] The volumes used by each service are writable by UID 1000 (test with a read-only check on the image layer).
- [ ] `make build` succeeds with the new users.

## Tests

- Unit tests `tests/test_hardening.py`: parse every `compose.yml` and assert the required keys (except the connector's listed exception); assert `docker_command` flags.
- `make lint` green (ruff, shellcheck).
- `e2e/` and `deploy/sim/` are locked. Do not edit them. The owner runs `make e2e-strict` after the change, because the locked checks may inspect container state.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-021 | The Satellite shall support running as user 1000 with privilege escalation disabled and all capabilities dropped when the recommended security context is applied. | R |

## Notes

- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): is a Docker-socket exception acceptable, or should the connector's per-turn runner move to a separate service with the socket (so the connector itself runs as 1000)? This decides whether the connector can meet the requirement fully.
- Deploy-sim containers in `deploy/sim/` are locked; this ticket does not change them.
- Blueprint rule 1 (the agent has no network except the tool server) is M02 work, not this ticket.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-020 | The Satellite shall run as non-root (UID/GID 1000) with privilege escalation disabled and all capabilities dropped when the recommended security context is applied. | R |
