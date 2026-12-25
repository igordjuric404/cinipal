---
id: M06-02
title: Redaction and storage allow-list before write
epic: M06
priority: P0
status: todo
size: M
depends_on: [M06-01]
reqs: [REQ-GOV-098, REQ-DEP-066, REQ-GOV-099, REQ-GOV-097, REQ-DEP-138]
---

## Goal

Every audit payload is filtered before it is written: token and PII patterns are removed, sensitive headers are replaced with `REDACTED`, and only allow-listed fields are stored, so the audit store never holds secrets, tool payloads, tool results, reasons or customer data.

## Current state

- `connector/app/messages.py`: `redact()` (line 37) removes Slack tokens (`_TOKEN_RE`, line 33) and secret forms of `_SECRET_KEYS` (line 34). It is applied to error text and to Slack messages (`redact_all`), not to the stored event `data`.
- `connector/app/flow.py` line 214 stores the whole agent `result` in `root_cause_posted`, unredacted. Line 377 stores `params` in `fix_executed`.
- No header filter exists. No PII patterns exist.
- `connector/app/judge.py` `_log` and `runbook.py` store free text unredacted.

## Scope

- `connector/app/audit_redact.py`: `redact_payload(category, activity_type, payload)` applied inside the writer of M06-01 before any row is written.
  - Secret rules: reuse `messages.redact` and its token and secret-form logic; the same function is used for every string in the payload.
  - Header rule: header names matching `authorization`, `cookie`, `set-cookie`, `x-api-key`, `proxy-authorization`, or any name containing `token`, `secret` or `password` become the literal `REDACTED`.
  - PII rule (D25): use **Microsoft Presidio** (`presidio-analyzer` / `presidio-anonymizer`) with custom recognizers where needed, configured via `audit.redaction.patterns` in the config file for email, card number, US SSN, and phone (instead of hand-rolled regex/Luhn PII detectors). Matches become `[pii]`. Keep the deterministic secret stripping (`messages.redact`), sensitive header stripping (`REDACTED`), per-`activity_type` field allow-list, and fail-closed write semantics in Cinipal.
  - Allow-list per `activity_type`: a field not on the list is dropped, not redacted. Tool `params`, tool response bodies and free-text `reason` are not on any list (REQ-GOV-097).
  - Telemetry rule (REQ-DEP-138): a `usage` category accepts only integer, enum and ID fields; any string outside an enum or ID format is rejected.
- Change the write sites: `fix_executed` keeps `action`, `target`, `http_status`, and the parameter name but not its value; `root_cause_posted` stores `message_ts`, `seen_before`, the `fix` action name and evidence references only (the full result moves to M06-04).

## Acceptance criteria

- [ ] A fixture with a Slack token, an `authorization` header, a card number, an email and a long hex secret produces a stored row with none of them (test asserts absence).
- [ ] Header values with names in the sensitive list are stored as `REDACTED` (literal, case-insensitive name match).
- [ ] A payload field not on the allow-list for its `activity_type` is absent from the stored row.
- [ ] `fix_executed` rows contain no `params` value and no tool response body.
- [ ] A `usage` record containing a free-text string is rejected by the writer with a clear error.
- [ ] Redaction runs before the row is written; a test that patches the writer to fail shows no partial row.

## Tests

- Unit tests in `tests/test_audit_redact.py` (new, unlocked): token patterns, secret forms, header rule, PII patterns, allow-list, telemetry rule. No network.
- Re-run `tests/test_messages.py` to confirm `messages.redact` is unchanged.
- `make test`, `make lint`.
- Live check (new, unlocked): `scripts/audit_check.py`, run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/audit_check.py`. It seeds a synthetic fault and checks the stored rows for absence of a planted fake token. Synthetic data only.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-098 | Audit and access records shall never include authentication secrets or tokens from request headers. | R |
| REQ-DEP-066 | Satellite audit records shall not contain authentication tokens from request headers. | R |
| REQ-GOV-099 | In API-activity records, sensitive header values (for example `authorization`, `set-cookie`) shall be replaced with the literal `REDACTED`. | R |
| REQ-GOV-097 | Audit records shall not include what was sent to the tool, what the tool returned, or the reason for the action. | R |
| REQ-DEP-138 | Traversal usage telemetry shall never contain customer data. | T |

## Notes

- Requirement text for REQ-DEP-066 and REQ-GOV-098 is the tokens-from-headers rule; REQ-DEP-066 is the Satellite wording and applies here to every audit record.
- Two replacement literals exist today: `[redacted]` in `messages.py` for text, `REDACTED` for headers. Keep both; the header literal is fixed by REQ-GOV-099.
- Question: which PII patterns are on by default (email, card, SSN, phone)? Customer-facing default needs an owner decision. **Default (applies unless the owner objects):** email, card, SSN and phone all on; the admin can turn them off.
- D21: M01-06 and M01-04 use redaction before importing legacy state. M02-05 retains the redacted result in the evidence ledger for verification; audit stores references and hashes, not result bodies. M04-09 owns the D11 evidence purge and M06-07 owns audit retention.
- Cross-epic: M12 owns metering; this ticket only defines the telemetry guard (REQ-DEP-138 is in M06 by assignment).
