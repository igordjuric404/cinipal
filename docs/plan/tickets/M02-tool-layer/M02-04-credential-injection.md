---
id: M02-04
title: Credential injection and write-credential isolation
epic: M02
priority: P0
status: done
size: M
depends_on: [M02-02, M02-03]
reqs: [REQ-DEP-089, REQ-DEP-090, REQ-DEP-094]
---

## Goal

Inject secrets into outbound requests inside the tool server, so the process that builds the request never holds the raw value. Placeholders must match a secret name exactly. Write credentials are used only by the action executor after approval.

## Current state

- No injection layer. The fix call is made by the connector after approval: `connector/app/flow.py` `execute()` (around line 360) calls `POST {ORDERS_SYNC_URL}/admin/fix/<path>` with `urllib`, using `X-Approved-By` and `X-Proposal-Id`. No credential is sent; `orders-sync` has no auth.
- The Claude token `CLAUDE_CODE_OAUTH_TOKEN` is passed to every agent container (`connector/app/agent.py`). It is the model token and stays in the agent (see M02-05, REQ-INT-006).
- Write credentials do not exist yet. Notes in `docs/product/gaps/02-deployment-data-security-gaps.md`.

## Scope

- Placeholder syntax in plugin and connection config: `$.load.<NAME>` in header values (the form used by the spec). Resolution happens in `tools/inject.py`, called by the tool server (M02-05) just before the outbound HTTP request.
- Exact match (REQ-DEP-090): the placeholder name must equal the secret's `name` exactly (case-sensitive, no prefix or suffix match). A placeholder with no matching secret fails the call with a clear error and sends nothing. An empty value is an error, never an empty header.
- Purposes: `read` secrets are resolved only in the tool server's read path. `write` secrets are resolved only by the action executor (`tools/executor.py`, new), and only for an approved action (the approval check is M02-06). The read path must not be able to load a `write` secret: `get_for_use` (M02-02) checks the caller.
- Secret `name` column added to `secrets` (migration in this ticket): `name` (text, unique per connection and purpose).
- The `orders-sync` fix call moves from `connector/app/flow.py` into the executor: the request is built from the plugin's write tool, `X-Approved-By` and `X-Proposal-Id` still set. The demo `orders-sync` takes no credential, so its placeholder list is empty; the path is still proven end to end.
- Logging: the request headers are never logged; the event log (`connector/app/eventlog.py`) stores the placeholder name only.

## Acceptance criteria

- [ ] A header `Authorization: $.load.TOKEN` is replaced with the secret named `TOKEN` in the outbound request (test against a local HTTP stub that records headers).
- [ ] A placeholder `$.load.token` (wrong case) or `$.load.TOKEN2` (no such secret) fails with no request sent.
- [ ] The tool server's read path cannot load a `purpose = write` secret (test: `get_for_use` raises for the read caller).
- [ ] The executor loads a `write` secret only with an approved action id (test: no approval id, no load).
- [ ] The raw value does not appear in: the event log, the Slack message, the agent input, any exception text (test with a marker value).
- [ ] `execute()` in `connector/app/flow.py` calls the executor and not `urllib` directly (test or grep check in `tests/test_consistency.py`).

## Tests

- Unit, `tests/test_inject.py` (new): exact match, case, missing name, empty value, log scan for the marker value.
- Unit, `tests/test_executor.py` (new, stub HTTP server on localhost, no external network): write secret only with approval id.
- Live (new, unlocked): `scripts/injection_check.py` run through `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/injection_check.py`: sets a test secret on a synthetic connection and checks the stub receives it.
- Locked `e2e/` and `make e2e-demo` must still pass (fix path unchanged for the user).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-089 | The sidecar shall replace `$.load.<NAME>` header placeholders with secret values before a request leaves the pod, so the Satellite process never sees the raw value. | R |
| REQ-DEP-090 | The sidecar shall require each secret key to match its `$.load` placeholder name exactly. | R |
| REQ-DEP-094 | Write credentials shall be stored encrypted and used only by the execution engine after approval, never passed to the agent. | R |

## Notes

- The spec says "sidecar" and "pod". Cinipal has no pod yet. In this epic the injection runs in-process in the tool server. The outbound-only gateway that holds credentials and sits in the customer network is M17 (blueprint section 3, M17). Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): confirm that the in-process version is accepted for M2.
- Cross-epic: M03 owns the approval record that M02-04 checks. M17 moves injection into the gateway.
