"""Unit tests for M06-02: redaction and per-activity storage allow-list."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "connector"))

from app import audit, audit_redact, eventlog, messages  # noqa: E402
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, migrate  # noqa: E402
from app.store import audit as store_audit  # noqa: E402
from app.store import events as store_events  # noqa: E402


def _memory_store():
    return MemoryStore()


def _pg_store():
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    org_id = create_org(store, f"m06-02-{uuid.uuid4()}")["org_id"]
    return store, org_id


# ---------------------------------------------------------------------------
# 1. Secret stripping (messages.redact tokens + auth schemes + long hex)
# ---------------------------------------------------------------------------

FAKE_JWT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
FAKE_HEX_SECRET = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


@pytest.mark.parametrize(
    "secret",
    [
        "xoxb-1111111111-2222222222-abcdefghijklmnop",
        "xapp-1-A0123456789-1234567890123-abcdef0123456789abcdef",
        "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789",
        "sk-proj-abcdefghijklmnopqrstuvwxyz0123456789",
        "sk-svcacct-abcdefghijklmnopqrstuvwxyz0123456789",
        "sk-1234567890abcdefghijklmnop",
        FAKE_JWT,
        FAKE_HEX_SECRET,
    ],
)
def test_secret_tokens_and_long_hex_redacted_in_stored_row(secret):
    store = _memory_store()
    log = eventlog.EventLog(store=store, org_id=DEFAULT_ORG_ID)
    log.add("C_SEC", "fix_executed", {
        "action": f"run_{secret}",
        "target": "orders-sync",
        "http_status": 200,
        "param_names": ["api_token"],
        "proposal_id": "prop-111111111111",
    })
    rows = [r for r in store_audit.list_audit_events(store, DEFAULT_ORG_ID) if r["incident_id"] == "C_SEC"]
    assert len(rows) == 1
    assert secret not in json.dumps(rows[0])
    assert "[redacted]" in rows[0]["payload"]["action"]


def test_env_secret_forms_and_bearer_redacted():
    out = audit_redact.redact_payload(
        "action",
        "api_request",
        {
            "method": "POST",
            "url": "https://api.example.com/v1?API_KEY=supersecretvalue999",
            "path": "/v1/Bearer supersecretbearertoken12345",
            "outcome": "Basic dXNlcjpwYXNzMTIzNDU2",
        },
    )
    dumped = json.dumps(out)
    assert "supersecretvalue999" not in dumped
    assert "supersecretbearertoken12345" not in dumped
    assert "dXNlcjpwYXNzMTIzNDU2" not in dumped
    assert out["outcome"] == "[redacted]"


# ---------------------------------------------------------------------------
# 2. Sensitive header stripping (REQ-GOV-099)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "header_name",
    [
        "Authorization",
        "authorization",
        "COOKIE",
        "Set-Cookie",
        "X-Api-Key",
        "x-api-key",
        "Proxy-Authorization",
        "X-Session-Token",
        "X-Webhook-Secret",
        "X-User-Password",
    ],
)
def test_sensitive_headers_replaced_with_literal_redacted(header_name):
    out = audit_redact.redact_payload(
        "system",
        "api_request",
        {
            "method": "GET",
            "path": "/v1/items",
            "http_status": 200,
            "headers": {
                header_name: "very-sensitive-value",
                "Content-Type": "application/json",
                "X-Request-Id": "req-12345",
            },
        },
    )
    assert out["headers"][header_name] == "REDACTED"
    assert out["headers"]["Content-Type"] == "application/json"
    assert out["headers"]["X-Request-Id"] == "req-12345"
    assert "very-sensitive-value" not in json.dumps(out)


def test_sensitive_header_list_values_replaced_with_redacted():
    out = audit_redact.redact_payload(
        "system",
        "outbound_call",
        {
            "method": "POST",
            "response_headers": {
                "Set-Cookie": ["sid=abc123; HttpOnly", "csrf=xyz789"],
                "X-Trace": "contact alice@example.com",
            },
        },
    )
    assert out["response_headers"]["Set-Cookie"] == ["REDACTED", "REDACTED"]
    assert out["response_headers"]["X-Trace"] == "contact [pii]"


# ---------------------------------------------------------------------------
# 3. PII redaction via Microsoft Presidio & config file toggles (D25)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kind,sample",
    [
        ("email", "Reach out to jane.doe@example.com for details"),
        ("email_query", "/v1/notify?contact=jane.doe@example.com&ok=1"),
        ("card", "Charged card 4532-0151-1283-0366 on checkout"),
        ("ssn", "Customer SSN is 123-45-6789 in the form"),
        ("phone", "Call +1-555-867-5309 or (415) 555-2671"),
    ],
)
def test_presidio_pii_patterns_redacted_by_default(kind, sample):
    out = audit_redact.redact_payload(
        "system",
        "api_request",
        {"method": "POST", "path": sample, "http_status": 200},
    )
    assert "[pii]" in out["path"], f"{kind} was not redacted: {out['path']!r}"
    for leak in ("jane.doe@example.com", "4532-0151-1283-0366", "123-45-6789", "555-867-5309", "555-2671"):
        assert leak not in out["path"]


def test_presidio_config_file_can_disable_individual_pii_patterns(tmp_path):
    cfg = tmp_path / "cinipal.yaml"
    cfg.write_text(
        "audit:\n"
        "  redaction:\n"
        "    patterns:\n"
        "      email: false\n"
        "      ssn: true\n",
        encoding="utf-8",
    )
    out = audit_redact.redact_payload(
        "system",
        "api_request",
        {"path": "user jane.doe@example.com ssn 123-45-6789"},
        config_path=cfg,
    )
    assert "jane.doe@example.com" in out["path"]
    assert "123-45-6789" not in out["path"]
    assert "[pii]" in out["path"]


def test_presidio_json_config_file_supported(tmp_path):
    cfg = tmp_path / "cinipal.json"
    cfg.write_text(
        json.dumps({"audit": {"redaction": {"patterns": {"phone": False}}}}),
        encoding="utf-8",
    )
    patterns = audit_redact.load_redaction_patterns(cfg)
    assert patterns == {"email": True, "card": True, "ssn": True, "phone": False}


def test_timestamps_are_not_corrupted_by_phone_pii():
    out = audit_redact.redact_payload(
        "investigation",
        "root_cause_posted",
        {"type": "root_cause_posted", "message_ts": "1734567890.123456"},
    )
    assert out["message_ts"] == "1734567890.123456"


# ---------------------------------------------------------------------------
# 4. Per-activity allow-list (REQ-GOV-097)
# ---------------------------------------------------------------------------


def test_fix_executed_allowlist_drops_param_values_and_response_body():
    event = audit.from_legacy(
        DEFAULT_ORG_ID,
        "C1",
        "fix_executed",
        {
            "proposal_id": "prop-aaaaaaaaaaaa",
            "action": "rotate_key",
            "target": "payment-webhook",
            "http_status": 200,
            "params": {"key_value": "SUPER_SECRET_VALUE", "service": "payment-webhook"},
            "response_body": "{\"secret\": \"raw tool response body\"}",
            "result": {"raw": "never store"},
            "reason": "free text reason from operator",
            "extra_unlisted": "drop me",
        },
    )
    assert event.payload == {
        "type": "fix_executed",
        "action": "rotate_key",
        "target": "payment-webhook",
        "http_status": 200,
        "param_names": ["key_value", "service"],
    }
    dumped = json.dumps(event.to_row(), default=str)
    for forbidden in ("SUPER_SECRET_VALUE", "raw tool response body", "never store", "free text reason", "drop me"):
        assert forbidden not in dumped


def test_root_cause_posted_allowlist_drops_full_result():
    event = audit.from_legacy(
        DEFAULT_ORG_ID,
        "C2",
        "root_cause_posted",
        {
            "message_ts": "1700000001.000200",
            "seen_before": {
                "runbook_id": "stale-prices",
                "source": "kb/runbooks/stale-prices.md",
                "count": 3,
                "exists": True,
                "raw_notes": "unlisted sub-field dropped",
            },
            "fix_action": "rebuild_price_cache",
            "evidence_refs": ["ev-1", "ev-2"],
            "result": {"root_cause": {"summary": "FULL_AGENT_RESULT_MUST_NOT_BE_STORED"}},
            "reason": "free text reason",
        },
    )
    assert event.payload == {
        "type": "root_cause_posted",
        "message_ts": "1700000001.000200",
        "seen_before": {
            "runbook_id": "stale-prices",
            "source": "kb/runbooks/stale-prices.md",
            "count": 3,
            "exists": True,
        },
        "fix_action": "rebuild_price_cache",
        "evidence_refs": ["ev-1", "ev-2"],
    }
    dumped = json.dumps(event.to_row(), default=str)
    assert "FULL_AGENT_RESULT_MUST_NOT_BE_STORED" not in dumped
    assert "unlisted sub-field dropped" not in dumped
    assert "free text reason" not in dumped


def test_unlisted_fields_are_dropped_not_redacted():
    out = audit_redact.redact_payload(
        "action",
        "action_approved",
        {
            "type": "fix_approved",
            "click_source": "slack",
            "params": {"a": "1"},
            "reason": "looks good to me",
            "tool_response": "ok",
            "arbitrary_field": "hello",
        },
    )
    assert out == {"type": "fix_approved", "click_source": "slack"}


# ---------------------------------------------------------------------------
# 5. Usage telemetry validation (REQ-DEP-138)
# ---------------------------------------------------------------------------


def test_usage_telemetry_accepts_integers_enums_and_ids():
    inv_id = str(uuid.uuid4())
    out = audit_redact.redact_payload(
        "usage",
        "usage_recorded",
        {
            "billable_action": "investigation",
            "status": "completed",
            "trigger_class": "auto",
            "trigger_source": "alert",
            "origin": "slack",
            "cost_basis": "api",
            "input_tokens": 1200,
            "output_tokens": 350,
            "turns": 2,
            "duration_ms": 4820,
            "investigation_id": inv_id,
            "incident_id": "C01234567",
        },
    )
    assert out["input_tokens"] == 1200
    assert out["billable_action"] == "investigation"
    assert out["investigation_id"] == inv_id


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"billable_action": "investigation", "note": "customer free text description"},
        {"billable_action": "not_a_real_enum"},
        {"status": "completed", "user_id": "jane.doe@example.com"},
        {"status": "completed", "session_id": "xoxb-1111111111-2222222222-secret"},
        {"input_tokens": 12.5},
        {"turns": True},
        {"extra": {"nested": "dict"}},
    ],
)
def test_usage_telemetry_rejects_free_text_and_disallowed_values(bad_payload):
    with pytest.raises(audit_redact.TelemetryValidationError):
        audit_redact.redact_payload("usage", "usage_recorded", bad_payload)


# ---------------------------------------------------------------------------
# 6. Fail-closed writer: no partial row when redaction fails
# ---------------------------------------------------------------------------


def test_writer_fails_closed_no_partial_row_in_memory():
    store = _memory_store()
    log = eventlog.EventLog(store=store, org_id=DEFAULT_ORG_ID)

    # First: EventLog.add with a broken redactor must write NEITHER events NOR audit_events.
    with mock.patch.object(audit_redact, "redact_payload", side_effect=audit_redact.AuditRedactionError("boom")):
        with pytest.raises(audit_redact.AuditRedactionError):
            log.add("C_FAIL", "fix_executed", {"action": "a", "target": "t", "http_status": 200})

    assert store_events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FAIL") == []
    assert [r for r in store_audit.list_audit_events(store, DEFAULT_ORG_ID) if r["incident_id"] == "C_FAIL"] == []

    # Second: batch insert where the 2nd row fails validation writes ZERO rows.
    good_row = audit.from_legacy(DEFAULT_ORG_ID, "C_BATCH", "bot_joined", {}).to_row()
    bad_row = {
        **audit.from_legacy(DEFAULT_ORG_ID, "C_BATCH", "bot_joined", {}).to_row(),
        "category": "usage",
        "activity_type": "usage_recorded",
        "payload": {"note": "free text must fail"},
    }
    with pytest.raises(audit_redact.TelemetryValidationError):
        store_audit.insert_audit_events(store, [good_row, bad_row])

    assert [r for r in store_audit.list_audit_events(store, DEFAULT_ORG_ID) if r["incident_id"] == "C_BATCH"] == []


def test_writer_fails_closed_no_partial_row_in_postgres():
    store, org_id = _pg_store()
    incident_id = f"C_PG_FAIL_{uuid.uuid4().hex[:8]}"
    good_row = audit.from_legacy(org_id, incident_id, "bot_joined", {}).to_row()
    bad_row = {
        **audit.from_legacy(org_id, incident_id, "bot_joined", {}).to_row(),
        "category": "usage",
        "activity_type": "usage_recorded",
        "payload": {"note": "free text must fail in postgres"},
    }
    with pytest.raises(audit_redact.TelemetryValidationError):
        store_audit.insert_audit_events(store, [good_row, bad_row])
    assert [r for r in store_audit.list_audit_events(store, org_id) if r["incident_id"] == incident_id] == []


def test_messages_redact_unchanged():
    assert messages.redact("tok xoxb-1111-2222-abcd") == "tok [redacted]"
