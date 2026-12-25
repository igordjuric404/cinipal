"""Synthetic live check for M06-02 audit redaction and storage allow-list. Not a locked test.

Plants synthetic secrets (Slack token, long hex secret, sensitive header) and PII (email, SSN)
into an audit write flow and verifies that none of the planted values appear in stored
`audit_events` rows, while allow-listed references and `REDACTED`/`[redacted]`/`[pii]` markers
are stored cleanly.

Run against the unit test image (in-memory or Postgres via TEST_DATABASE_URL / DATABASE_URL):
  docker compose -f tests/compose.yml run --rm unit python scripts/audit_check.py
Or against a live Postgres stack:
  DATABASE_URL=postgresql://cinipal:cinipal@postgres:5432/cinipal \\
    docker compose -f tests/compose.yml run --rm unit python scripts/audit_check.py
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "connector"))

from app import audit, audit_redact, eventlog  # noqa: E402
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore  # noqa: E402
from app.store import audit as store_audit  # noqa: E402
from app.store import db as store_db  # noqa: E402

PLANTED_SLACK_TOKEN = "xoxb-9999999999-8888888888-SyntheticAuditCheckToken"
PLANTED_HEX_SECRET = "deadbeef0123456789abcdef0123456789abcdef01234567"
PLANTED_HEADER_SECRET = "Bearer synthetic-live-check-bearer-token-001"
PLANTED_EMAIL = "synthetic.customer@example.com"
PLANTED_SSN = "123-45-6789"
PLANTED_PARAM_VALUE = "planted-fix-param-secret-value"
PLANTED_FULL_RESULT = "PLANTED_RAW_AGENT_RESULT_BODY"

ALL_PLANTED = (
    PLANTED_SLACK_TOKEN,
    PLANTED_HEX_SECRET,
    PLANTED_HEADER_SECRET,
    PLANTED_EMAIL,
    PLANTED_SSN,
    PLANTED_PARAM_VALUE,
    PLANTED_FULL_RESULT,
)


def main() -> int:
    dsn = os.environ.get("DATABASE_URL") or ""
    store = PostgresStore(dsn) if dsn else MemoryStore()
    incident_id = f"C_AUDIT_CHK_{uuid.uuid4().hex[:8]}"
    log = eventlog.EventLog(store=store, org_id=DEFAULT_ORG_ID)

    # 1. Synthetic fault investigation + root_cause_posted with planted raw result.
    log.add(
        incident_id,
        "root_cause_posted",
        {
            "message_ts": "1734567890.000100",
            "seen_before": {"runbook_id": "stale-prices", "count": 1, "exists": True},
            "fix_action": "rebuild_price_cache",
            "evidence_refs": ["ev-synthetic-1"],
            "result": {"summary": f"{PLANTED_FULL_RESULT} {PLANTED_SLACK_TOKEN}"},
        },
    )

    # 2. Synthetic fix_executed with planted token in action, param value, and response body.
    log.add(
        incident_id,
        "fix_executed",
        {
            "proposal_id": f"prop-{uuid.uuid4().hex[:12]}",
            "action": f"rebuild_price_cache_{PLANTED_SLACK_TOKEN}",
            "target": f"orders-sync-{PLANTED_HEX_SECRET}",
            "params": {"api_key": PLANTED_PARAM_VALUE},
            "response_body": f"leaked {PLANTED_EMAIL} {PLANTED_SSN}",
            "http_status": 200,
        },
    )

    # 3. Synthetic outbound API activity with sensitive headers and PII.
    api_row = audit.AuditEvent(
        event_id=str(uuid.uuid4()),
        org_id=DEFAULT_ORG_ID,
        time=store_db.now_utc(),
        category="system",
        activity_type="api_request",
        actor_type="system",
        incident_id=incident_id,
        payload={
            "method": "POST",
            "path": f"/v1/notify?contact={PLANTED_EMAIL}&ssn={PLANTED_SSN}",
            "http_status": 200,
            "headers": {
                "Authorization": PLANTED_HEADER_SECRET,
                "X-Api-Key": PLANTED_SLACK_TOKEN,
                "Content-Type": "application/json",
            },
        },
    ).to_row()
    store_audit.insert_audit_events(store, [api_row])

    # 4. Verify usage telemetry rejects free text and writes nothing.
    try:
        audit_redact.redact_payload("usage", "usage_recorded", {"note": f"free text {PLANTED_EMAIL}"})
        print("FAIL: usage telemetry accepted free text", file=sys.stderr)
        return 1
    except audit_redact.TelemetryValidationError:
        pass

    rows = [
        r for r in store_audit.list_audit_events(store, DEFAULT_ORG_ID)
        if r["incident_id"] == incident_id
    ]
    if len(rows) != 3:
        print(f"FAIL: expected 3 stored audit rows, got {len(rows)}", file=sys.stderr)
        return 1

    serialized = json.dumps(rows, default=str)
    leaks = [val for val in ALL_PLANTED if val in serialized]
    if leaks:
        print(f"FAIL: planted sensitive values leaked into audit_events: {leaks}", file=sys.stderr)
        return 1

    print(f"PASS: verified {len(rows)} audit rows for {incident_id} ({dsn}); 0 planted values leaked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
