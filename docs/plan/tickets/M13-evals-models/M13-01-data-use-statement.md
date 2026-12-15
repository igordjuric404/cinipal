---
id: M13-01
title: Data-use statement and no-export check
epic: M13
priority: P1
status: dropped
size: S
depends_on: []
reqs: []
---

## Goal
Write down, in one place, that Cinipal does not train or improve models on customer data and does not share one customer's data with another, and add a check that fails the build if code starts to export incident data or call a training endpoint. Also make the model provider's data terms an explicit, checked setting.

## Current state
- Cinipal does not train models (per the gap map), but there is no written data-use statement in the repo. `README.md`, `docs/deploy.md` and `docs/knowledge-base.md` do not state it.
- Incident data leaves the stack in three ways: the agent container calls the Claude API (`agent/bin/cinipal-agent`, `--model "${AGENT_MODEL:-sonnet}"`), Slack messages are posted by `connector/app/messages.py` and the stand-in, and Loki and Prometheus are queried read-only (`agent/bin/cinipal-logs`, `agent/bin/cinipal-metrics`). No code path uploads incident data for training, but nothing checks that.
- No setting says whether the model provider's retention terms were confirmed. `.env.example` has no such key.
- `connector/app/agent.py` starts each turn with `docker run cinipal-agent <turn>`; its network flags are the egress boundary for the agent and must be read before writing the check.

## Scope
- Add `docs/policy/data-use.md` with four statements: (1) no training, fine-tuning or model improvement on customer data; (2) no use of one customer's data for another customer; (3) Slack, Loki, Prometheus and Grafana data is used only to run the customer's investigations; (4) the model providers in use and the data terms that apply to them (filled in by the owner). Link it from `README.md`.
- Add `MODEL_DATA_TERMS` to `.env.example` and `connector/compose.yml` with values `confirmed` or `unconfirmed` (default `unconfirmed`).
- `connector/app/main.py`: `GET /health` returns `model_data_terms`; on startup the connector logs a warning when the value is `unconfirmed`. It does not refuse to start (the demo must keep running).
- `tests/test_data_use.py`: a static check that fails when a string for a training, fine-tuning, bulk-export or unknown outbound upload endpoint appears in `connector/app/` or `agent/bin/`, outside an allowlist file. The allowlist lives in the test file.
- Document the check in `docs/policy/data-use.md` so a reviewer knows what it does and does not prove.

## Acceptance criteria
- [ ] `docs/policy/data-use.md` exists with the four statements above; the provider list is marked for the owner to confirm.
- [ ] `README.md` links to the statement.
- [ ] `MODEL_DATA_TERMS` is in `.env.example` and `connector/compose.yml`, default `unconfirmed`.
- [ ] `GET :8070/health` includes `model_data_terms`; with `unconfirmed` the connector logs one warning line at start.
- [ ] `tests/test_data_use.py` fails when a new training or export call string is added to `connector/app/` (checked by adding one in a temp copy in the test).
- [ ] The test passes on the current tree with no allowlist entries beyond those in the test file.
- [ ] `make test` and `make lint` pass.

## Tests
- Unit (`tests/test_data_use.py`, no network): the static scan above; the policy file exists and contains the four headings; `/health` shape with a fake config.
- No e2e. No locked test is touched.
- Live: none. The check is static.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Gap-map notes (partial today): no written statement; add a data-use statement and a check that nothing exports incident data. REQ-DEP-151 also asks for a provider-side zero-retention check; this ticket only records and warns on the setting. The zero-retention requirement itself (REQ-DEP-153 in the spec, not in this epic) is not built here.
- Cross-epic: M17 (gateway, egress allowlist) will replace the static check with a network-level one. M06 (redaction) is where redaction rules live.
- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): Which model providers and data terms apply today? The Claude subscription path and any API or Bedrock option have different retention terms. Who confirms `MODEL_DATA_TERMS=confirmed`?
- Question: Should the statement be reviewed by legal before it is published on the Trust page? **Default (applies unless the owner objects):** yes; hold publication until reviewed.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-142 | Traversal shall not use customer data for cross-customer training, model improvement or service optimization, unless otherwise agreed for identifiable data. | R,T |
| REQ-DEP-151 | Resolve shall not use one customer's data to train models for other customers. | R |
