"""Synthetic live check for audit redaction, the storage allow-list and the action history split. Not a locked test.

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

import io
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "connector"))

from fastapi.testclient import TestClient  # noqa: E402

from app import audit, audit_redact, eventlog, outbound  # noqa: E402
from app import flow as flow_mod  # noqa: E402
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore  # noqa: E402
from app.store import (  # noqa: E402
    action_history,
    investigations,
    migrate,
    proposals,
)
from app.store import audit as store_audit  # noqa: E402
from app.store import db as store_db  # noqa: E402
from control.app import create_app  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.passwords import hash_password  # noqa: E402
from control.security import CSRF_COOKIE, SESSION_COOKIE  # noqa: E402
from control.settings import Settings  # noqa: E402
from control.store import ApiKey, MemoryAuthStore, PostgresAuthStore  # noqa: E402

PLANTED_SLACK_TOKEN = "xoxb-9999999999-8888888888-SyntheticAuditCheckToken"
PLANTED_HEX_SECRET = "deadbeef0123456789abcdef0123456789abcdef01234567"
PLANTED_HEADER_SECRET = "Bearer synthetic-live-check-bearer-token-001"
PLANTED_EMAIL = "synthetic.customer@example.com"
PLANTED_SSN = "123-45-6789"
PLANTED_PARAM_VALUE = "planted-fix-param-secret-value"
PLANTED_FULL_RESULT = "PLANTED_RAW_AGENT_RESULT_BODY"
PLANTED_USER_PASSWORD = "SyntheticAuditCheckPassword!2026"

ALL_PLANTED = (
    PLANTED_SLACK_TOKEN,
    PLANTED_HEX_SECRET,
    PLANTED_HEADER_SECRET,
    PLANTED_EMAIL,
    PLANTED_SSN,
    PLANTED_PARAM_VALUE,
    PLANTED_FULL_RESULT,
    PLANTED_USER_PASSWORD,
)


def check_action_history(store) -> str | None:
    """M01-05: approve a fix with a fake Slack client and orders-sync, then join both tables. Returns the failure."""
    channel, proposal_id = f"C_HIST_{uuid.uuid4().hex[:8]}", f"prop-{uuid.uuid4().hex[:12]}"
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id=channel)
    proposals.create_proposal(
        store, DEFAULT_ORG_ID, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id=channel,
        slack_ts="1.1", action="restart_consumer", target="orders-sync",
    )
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Synthetic"}}
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", eventlog.EventLog(store=store), store=store)
    flow.agent_turn = MagicMock(return_value=None)
    os.environ["CINIPAL_ADMIN_SLACK_IDS"] = "U1"

    def transport(req, timeout):
        resp = io.BytesIO(PLANTED_FULL_RESULT.encode())
        resp.status = 200
        return resp

    flow.outbound = outbound.OutboundClient(store, DEFAULT_ORG_ID, transport=transport)
    params, reason = {"note": PLANTED_SLACK_TOKEN}, f"why {PLANTED_PARAM_VALUE}"
    flow.proposals[proposal_id] = {
        "state": "pending", "channel": channel, "ts": "1.1", "investigation_id": inv["id"],
        "fix": {"action": "restart_consumer", "target": "orders-sync", "params": params, "reason": reason},
        "plan": {"action": "restart_consumer", "service": "orders-sync", "path": "x", "params": params},
    }
    flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": "U1"}}, approve=True)

    planted = (PLANTED_SLACK_TOKEN, PLANTED_PARAM_VALUE, PLANTED_FULL_RESULT)
    audit_rows = [r for r in store_audit.list_audit_events(store, DEFAULT_ORG_ID) if r["proposal_id"] == proposal_id]
    history = action_history.list_action_history(store, DEFAULT_ORG_ID, proposal_id=proposal_id)
    types = {r["activity_type"] for r in audit_rows}
    if not {"action_approved", "action_executed", "integration_call"} <= types or len(history) != 1:
        return f"approved fix: audit rows {sorted(types)}, {len(history)} action_history rows"
    if any(r["dedupe_key"] != r["event_id"] or r["investigation_id"] != inv["id"] for r in audit_rows):
        return "an audit row has a wrong dedupe_key or investigation_id"
    if any(v in json.dumps(audit_rows, default=str) for v in planted):
        return "action content leaked into audit_events"
    if not all(v in json.dumps(history, default=str) for v in planted):
        return "action_history lacks the parameters, reason or result"
    return None


def main() -> int:
    dsn = os.environ.get("DATABASE_URL") or ""
    if dsn:
        migrate.apply_migrations(dsn)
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

    failure = check_action_history(store)
    if failure:
        print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    # 5. M06-06 scripted synthetic sign-in, role change, /api/v1 request, and logout check.
    auth_store = PostgresAuthStore(store) if dsn else MemoryAuthStore()
    audit_store = store if dsn else auth_store.db
    auth_store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
    suffix = uuid.uuid4().hex[:8]
    admin = auth_store.create_local_user(
        DEFAULT_ORG_ID, f"audit-admin-{suffix}@example.test", hash_password(PLANTED_USER_PASSWORD), role="admin"
    )
    member = auth_store.create_local_user(
        DEFAULT_ORG_ID, f"audit-member-{suffix}@example.test", hash_password(PLANTED_USER_PASSWORD), role="member"
    )
    plain_api_key = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=DEFAULT_ORG_ID,
            kind="personal",
            owner_user_id=admin.id,
            prefix=key_prefix(plain_api_key),
            key_hash=hash_api_key(plain_api_key),
            created_by=admin.id,
            created_at=store_db.now_utc(),
        )
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        web_dist = Path(tmpdir)
        (web_dist / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
        app = create_app(
            Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=web_dist),
            auth_store,
            DEFAULT_ORG_ID,
            audit_store=audit_store,
        )
        client = TestClient(app, base_url="http://localhost:3100", follow_redirects=False)
        client.get("/auth/providers")
        csrf = client.cookies.get(CSRF_COOKIE, "")
        # Failed sign-in
        r_fail = client.post(
            "/auth/local/login",
            json={"email": admin.email, "password": "wrong-password"},
            headers={"X-CSRF-Token": csrf},
        )
        if r_fail.status_code != 401:
            print(f"FAIL: expected 401 on bad login, got {r_fail.status_code}", file=sys.stderr)
            return 1
        # Successful sign-in
        r_ok = client.post(
            "/auth/local/login",
            json={"email": admin.email, "password": PLANTED_USER_PASSWORD},
            headers={"X-CSRF-Token": csrf},
        )
        if r_ok.status_code != 200:
            print(f"FAIL: expected 200 on login, got {r_ok.status_code}", file=sys.stderr)
            return 1
        session_cookie = client.cookies.get(SESSION_COOKIE, "")
        # Role change via API key
        r_role = client.patch(
            f"/api/v1/users/{member.id}/role",
            json={"role": "admin"},
            headers={"Authorization": f"Bearer {plain_api_key}"},
        )
        if r_role.status_code != 200:
            print(f"FAIL: expected 200 on role change, got {r_role.status_code}", file=sys.stderr)
            return 1
        # Logout
        csrf_after = client.cookies.get(CSRF_COOKIE, "")
        r_out = client.post("/auth/logout", headers={"X-CSRF-Token": csrf_after})
        if r_out.status_code != 204:
            print(f"FAIL: expected 204 on logout, got {r_out.status_code}", file=sys.stderr)
            return 1

    id_rows = store_audit.list_audit_events(audit_store, DEFAULT_ORG_ID)
    seen_types = {r["activity_type"] for r in id_rows}
    required = {"auth.failed", "auth.login", "role.changed", "api.request", "auth.logout"}
    missing = required - seen_types
    if missing:
        print(f"FAIL: missing M06-06 audit event types: {sorted(missing)}", file=sys.stderr)
        return 1
    id_serialized = json.dumps(id_rows, default=str)
    id_secrets = (PLANTED_USER_PASSWORD, plain_api_key, session_cookie)
    id_leaks = [s for s in id_secrets if s and s in id_serialized]
    if id_leaks:
        print("FAIL: identity secret leaked into audit_events", file=sys.stderr)
        return 1

    print(
        f"PASS: verified {len(rows)} redaction rows and {len(id_rows)} identity/API audit rows "
        f"({dsn or 'memory'}); 0 planted values leaked."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
