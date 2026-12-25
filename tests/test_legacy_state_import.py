"""M01-06: Redacted legacy state import, deduplication, investigation mapping, count check, and cut-over."""

from __future__ import annotations

import json
import os
import stat
import uuid
from pathlib import Path

import pytest
from app import audit_redact, legacy_import
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    create_org,
    events,
    investigations,
    migrate,
)
from app.store import audit as store_audit
from app.store import legacy_import as store_legacy
from conftest import ROOT

FIXTURE = ROOT / "tests" / "fixtures" / "events_legacy.jsonl"


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    """(store, org_id) on MemoryStore, and on Postgres when DATABASE_URL is set."""
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m01-06-{uuid.uuid4()}")["org_id"]


def _write_jsonl(path: Path, lines: list[dict | str]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for item in lines:
            if isinstance(item, str):
                f.write(item + "\n")
            else:
                f.write(json.dumps(item) + "\n")


def test_secret_is_redacted_and_allowlisted_before_first_db_write(world, tmp_path, monkeypatch):
    store, org_id = world
    raw_file = tmp_path / "events.jsonl"
    secret_slack = "xoxb-111111111111-222222222222-SUPERSECRETTOKEN1234"
    secret_bearer = "Bearer sk-ant-api03-SECRETBEARERVALUE9999"
    secret_param = "db-password-ULTRASECRET"
    pii_email = "alice.operator@example.com"

    _write_jsonl(raw_file, [
        {
            "ts": "2026-12-04T10:00:00.000+00:00",
            "incident_id": "C-SEC-1",
            "type": "fix_proposed",
            "data": {
                "proposal_id": "prop-sec1",
                "message_ts": "1700000001.000100",
                "action": "rebuild_price_cache",
                "target": "orders-sync",
                "allowed": True,
                "params": {"token": secret_param},
                "result": {"body": secret_slack},
                "reason": f"triggered by {pii_email} with {secret_bearer}",
                "disallowed_extra": secret_param,
            },
        },
        {
            "ts": "2026-12-04T10:00:01.000+00:00",
            "incident_id": "C-SEC-1",
            "type": "api_request",
            "data": {
                "method": "POST",
                "url": f"https://api.example.com/v1?api_key={secret_param}&contact={pii_email}",
                "http_status": 200,
                "headers": {
                    "Authorization": secret_bearer,
                    "X-Custom-Note": f"user {pii_email}",
                },
                "response_body": secret_slack,
            },
        },
        {
            "ts": "2026-12-04T10:00:02.000+00:00",
            "incident_id": "C-SEC-1",
            "type": "agent_started",
            "data": {
                "session_id": f"sess-{secret_slack}",
                "container": f"agent-{secret_bearer}",
            },
        },
    ])

    captured_writes: list[list[dict]] = []
    real_persist = store_legacy.persist_and_verify_events

    def spy_persist(st, oid, rows, **kwargs):
        captured_writes.append(rows)
        return real_persist(st, oid, rows, **kwargs)

    monkeypatch.setattr(store_legacy, "persist_and_verify_events", spy_persist)

    res = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert res.status == "completed"
    assert res.expected_count == 3
    assert res.verified_count == 3

    # Verify the payload handed to the VERY FIRST database write already has no secrets/PII/disallowed fields.
    assert len(captured_writes) == 1
    first_write_dump = json.dumps(captured_writes[0], default=str)
    for forbidden in (secret_slack, secret_bearer, secret_param, pii_email):
        assert forbidden not in first_write_dump

    # Verify persisted rows in both `events` and `audit_events`.
    stored_events = events.list_events(store, org_id, incident_id="C-SEC-1")
    assert len(stored_events) == 3
    stored_dump = json.dumps(stored_events, default=str)
    for forbidden in (secret_slack, secret_bearer, secret_param, pii_email):
        assert forbidden not in stored_dump

    fix_ev = next(e for e in stored_events if e["type"] == "fix_proposed")
    assert "params" not in fix_ev["data"]
    assert "result" not in fix_ev["data"]
    assert "reason" not in fix_ev["data"]
    assert "disallowed_extra" not in fix_ev["data"]
    assert fix_ev["data"]["action"] == "rebuild_price_cache"

    api_ev = next(e for e in stored_events if e["type"] == "api_request")
    assert "response_body" not in api_ev["data"]
    assert api_ev["data"]["headers"]["Authorization"] == audit_redact.REDACTED_HEADER
    assert audit_redact.REDACTED_PII in api_ev["data"]["headers"]["X-Custom-Note"]
    assert audit_redact.REDACTED_SECRET in api_ev["data"]["url"]
    assert audit_redact.REDACTED_PII in api_ev["data"]["url"]

    stored_audit = store_audit.list_audit_events(store, org_id)
    assert len(stored_audit) == 3
    audit_dump = json.dumps(stored_audit, default=str)
    for forbidden in (secret_slack, secret_bearer, secret_param, pii_email):
        assert forbidden not in audit_dump


def test_deduplicates_on_ts_incident_type_and_maps_investigation_ids(world, tmp_path):
    store, org_id = world
    existing_inv = investigations.create_investigation(
        store, org_id, slack_channel_id="C100", thread_ts=""
    )
    alert_inv = investigations.create_investigation(
        store, org_id, alert_record_id="alert-42"
    )

    raw_file = tmp_path / "events.jsonl"
    _write_jsonl(raw_file, [
        {"ts": "2026-12-04T10:00:00.000+00:00", "incident_id": "C100", "type": "agent_started", "data": {"session_id": "s-1"}},
        # Duplicate (ts, incident_id, type) with equivalent Z timezone format:
        {"ts": "2026-12-04T10:00:00Z", "incident_id": "C100", "type": "agent_started", "data": {"session_id": "s-dup"}},
        # Mapped to existing alert investigation:
        {"ts": "2026-12-04T10:01:00+00:00", "incident_id": "alert-42", "type": "root_cause_posted", "data": {"message_ts": "1.2"}},
        # New incident creates an investigation and maps both events to it:
        {"ts": "2026-12-04T10:02:00+00:00", "incident_id": "C-NEW", "type": "channel_seen", "data": {}},
        {"ts": "2026-12-04T10:02:05+00:00", "incident_id": "C-NEW", "type": "bot_joined", "data": {}},
        # Empty incident_id maps to investigation_id=None:
        {"ts": "2026-12-04T10:03:00+00:00", "incident_id": "", "type": "error", "data": {}},
        # Unreadable/corrupt lines are skipped:
        "not json at all",
        "[1, 2, 3]",
        {"ts": "not-a-timestamp", "incident_id": "C100", "type": "error", "data": {}},
    ])

    res = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert res.status == "completed"
    assert res.expected_count == 5
    assert res.imported_count == 5
    assert res.verified_count == 5
    assert res.duplicate_count == 1
    assert res.skipped_count == 3

    c100_events = events.list_events(store, org_id, incident_id="C100")
    assert len(c100_events) == 1
    assert c100_events[0]["investigation_id"] == existing_inv["id"]
    assert c100_events[0]["data"]["session_id"] == "s-1"

    alert_events = events.list_events(store, org_id, incident_id="alert-42")
    assert len(alert_events) == 1
    assert alert_events[0]["investigation_id"] == alert_inv["id"]

    cnew_events = events.list_events(store, org_id, incident_id="C-NEW")
    assert len(cnew_events) == 2
    assert cnew_events[0]["investigation_id"] is not None
    assert cnew_events[0]["investigation_id"] == cnew_events[1]["investigation_id"]
    assert investigations.get_investigation(store, org_id, cnew_events[0]["investigation_id"]) is not None

    empty_events = events.list_events(store, org_id, incident_id="")
    assert len(empty_events) == 1
    assert empty_events[0]["investigation_id"] is None


def test_second_run_adds_no_rows_and_raw_file_cannot_be_read_after_cutover(world, tmp_path):
    store, org_id = world
    raw_file = tmp_path / "events.jsonl"
    raw_file.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")

    first = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert first.status == "completed"
    # Fixture has 6 readable lines, of which lines 5 and 6 share the same (ts, incident_id, type).
    assert first.expected_count == 5
    assert first.duplicate_count == 1
    assert first.skipped_count == 3
    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is True

    # After verified cut-over, the app cannot read the raw legacy file.
    assert not raw_file.exists()
    with pytest.raises(FileNotFoundError):
        raw_file.read_text(encoding="utf-8")

    events_after_first = events.list_events(store, org_id)
    audit_after_first = store_audit.list_audit_events(store, org_id)
    assert len(events_after_first) == 5
    assert len(audit_after_first) == 5

    # Even if another file is placed at the path, a second run is a no-op and adds zero rows.
    _write_jsonl(raw_file, [
        {"ts": "2026-12-05T00:00:00+00:00", "incident_id": "C999", "type": "error", "data": {}},
    ])
    second = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert second.status == "already_completed"
    assert second.imported_count == 0
    assert events.list_events(store, org_id) == events_after_first
    assert store_audit.list_audit_events(store, org_id) == audit_after_first


def test_failed_count_check_rolls_back_and_does_not_mark_cutover_complete(world, tmp_path):
    store, org_id = world
    raw_file = tmp_path / "events.jsonl"
    _write_jsonl(raw_file, [
        {"ts": "2026-12-04T10:00:00+00:00", "incident_id": "C200", "type": "agent_started", "data": {"session_id": "s-1"}},
        {"ts": "2026-12-04T10:00:01+00:00", "incident_id": "C200", "type": "agent_finished", "data": {"session_id": "s-1", "ok": True}},
    ])

    def failing_verify(verified_events, verified_audit, expected):
        raise legacy_import.LegacyImportVerificationError(
            f"simulated mismatch: {verified_events}/{verified_audit} != {expected}"
        )

    with pytest.raises(legacy_import.LegacyImportVerificationError):
        legacy_import.import_legacy_events(store, org_id, raw_file, verify_hook=failing_verify)

    # Transaction rolled back, cut-over NOT marked complete, raw file still present for retry.
    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is False
    assert events.list_events(store, org_id) == []
    assert store_audit.list_audit_events(store, org_id) == []
    assert raw_file.exists()

    # A subsequent healthy run succeeds and completes cut-over.
    retry = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert retry.status == "completed"
    assert retry.verified_count == 2
    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is True
    assert not raw_file.exists()


def test_failed_redaction_aborts_before_any_db_write(world, tmp_path, monkeypatch):
    store, org_id = world
    raw_file = tmp_path / "events.jsonl"
    _write_jsonl(raw_file, [
        {"ts": "2026-12-04T10:00:00+00:00", "incident_id": "C300", "type": "error", "data": {}},
    ])

    db_called = False

    def fail_if_called(*args, **kwargs):
        nonlocal db_called
        db_called = True
        raise AssertionError("DB write must not run when redaction fails")

    def broken_redact(*args, **kwargs):
        raise audit_redact.AuditRedactionError("redaction engine unavailable")

    monkeypatch.setattr(store_legacy, "persist_and_verify_events", fail_if_called)
    monkeypatch.setattr(audit_redact, "redact_payload", broken_redact)

    with pytest.raises(audit_redact.AuditRedactionError):
        legacy_import.import_legacy_events(store, org_id, raw_file)

    assert db_called is False
    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is False
    assert raw_file.exists()


def test_failed_file_removal_does_not_mark_cutover_complete_and_retry_dedupes(world, tmp_path, monkeypatch):
    store, org_id = world
    raw_file = tmp_path / "events.jsonl"
    _write_jsonl(raw_file, [
        {"ts": "2026-12-04T10:00:00+00:00", "incident_id": "C400", "type": "channel_seen", "data": {}},
    ])

    real_remove = legacy_import.remove_raw_legacy_file

    def fail_remove(*args, **kwargs):
        raise OSError("simulated unlink failure")

    monkeypatch.setattr(legacy_import, "remove_raw_legacy_file", fail_remove)
    with pytest.raises(OSError, match="simulated unlink failure"):
        legacy_import.import_legacy_events(store, org_id, raw_file)

    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is False
    assert raw_file.exists()
    assert len(events.list_events(store, org_id, incident_id="C400")) == 1

    # Retry succeeds without adding duplicate rows, removes raw file, and marks cut-over complete.
    monkeypatch.setattr(legacy_import, "remove_raw_legacy_file", real_remove)
    retry = legacy_import.import_legacy_events(store, org_id, raw_file)
    assert retry.status == "completed"
    assert retry.imported_count == 0
    assert retry.verified_count == 1
    assert len(events.list_events(store, org_id, incident_id="C400")) == 1
    assert store_legacy.is_cutover_complete(store, org_id, legacy_import.EVENTS_SOURCE) is True
    assert not raw_file.exists()


def test_archive_dir_must_be_outside_data_dir_and_moves_raw_file(tmp_path):
    store = MemoryStore()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    raw_file = data_dir / "events.jsonl"
    _write_jsonl(raw_file, [
        {"ts": "2026-12-04T10:00:00+00:00", "incident_id": "C500", "type": "channel_seen", "data": {}},
    ])

    # Rejects archive directory inside the app's data directory.
    inside_archive = data_dir / "archive"
    with pytest.raises(ValueError, match="outside the app's data directory"):
        legacy_import.import_legacy_events(store, DEFAULT_ORG_ID, raw_file, archive_dir=inside_archive)
    assert store_legacy.is_cutover_complete(store, DEFAULT_ORG_ID, legacy_import.EVENTS_SOURCE) is False
    assert raw_file.exists()

    # Accepts archive directory outside the app's data directory.
    outside_archive = tmp_path / "outside-archive"
    res = legacy_import.import_legacy_events(store, DEFAULT_ORG_ID, raw_file, archive_dir=outside_archive)
    assert res.status == "completed"
    assert not raw_file.exists()
    archived = Path(res.archived_to)
    assert archived.exists()
    assert stat.S_IMODE(archived.stat().st_mode) == 0o000
    # Restore permissions so tmp_path cleanup can remove it cleanly.
    archived.chmod(0o600)


def test_cutover_rules_for_open_drafts_and_judge_state(world, tmp_path):
    store, org_id = world
    secret = "xoxb-111111111111-222222222222-DRAFTSECRET999999"
    email = "oncall@example.com"
    valid_sha = "a" * 64

    drafts_file = tmp_path / "runbook-drafts.json"
    drafts_file.write_text(json.dumps({
        "rb-open-1": {
            "id": "rb-open-1",
            "channel": "C700",
            "channel_name": "inc-0001-prices",
            "message_ts": "1700000001.000100",
            "state": "open",
            "runbook_id": "stale-prices",
            "kind": "update",
            "base_sha": valid_sha,
            "what_changed": f"fixed with {secret}",
            "text": f"Contact {email} if broken; token={secret}",
            "cut": False,
            "created_at": "2026-12-04T10:00:00+00:00",
            "session_id": "sess-1",
            "incident": {
                "summary": f"root cause {secret}",
                "fix_action": "rebuild_price_cache",
                "fix_approved_by": "U1",
                "disallowed_nested": secret,
            },
            "raw_params": {"secret": secret},
        },
        "rb-saved-2": {
            "id": "rb-saved-2",
            "state": "saved",
            "text": "should not be imported",
        },
    }), encoding="utf-8")

    persisted_drafts: list[dict] = []

    def persist_drafts(st, oid, prepared):
        del st, oid
        dump = json.dumps(prepared.items)
        assert secret not in dump
        assert email not in dump
        persisted_drafts.extend(prepared.items)
        return len(prepared.items), len(persisted_drafts)

    draft_res = legacy_import.cutover_legacy_drafts(
        store, org_id, drafts_file, persist_and_verify_fn=persist_drafts
    )
    assert draft_res.status == "completed"
    assert draft_res.expected_count == 1
    assert draft_res.skipped_count == 1
    assert not drafts_file.exists()
    assert len(persisted_drafts) == 1
    assert persisted_drafts[0]["id"] == "rb-open-1"
    assert persisted_drafts[0]["base_sha"] == valid_sha
    assert "raw_params" not in persisted_drafts[0]
    assert "disallowed_nested" not in persisted_drafts[0]["incident"]
    assert audit_redact.REDACTED_SECRET in persisted_drafts[0]["what_changed"]
    assert audit_redact.REDACTED_PII in persisted_drafts[0]["text"]

    # Second run is a no-op.
    assert legacy_import.cutover_legacy_drafts(
        store, org_id, drafts_file, persist_and_verify_fn=persist_drafts
    ).status == "already_completed"

    # Judge state cut-over uses the same rules.
    judge_file = tmp_path / "judge-state.json"
    judge_file.write_text(json.dumps({
        "version": 1,
        "hub_channel": "C-HUB",
        "start_ts": "1700000001.000100",
        "running": {
            "id": "j-1",
            "started_at": 1700000000.0,
            "channel": "C700",
            "starter": "U1",
            "starter_name": email,
            "reason": f"triggered {secret}",
            "extra_secret": secret,
        },
        "last_ended_at": 1699999000.0,
        "day": "2026-12-04",
        "started_today": 2,
        "unallowed_top": secret,
    }), encoding="utf-8")

    persisted_judge: list[dict] = []

    def persist_judge(st, oid, prepared):
        del st, oid
        dump = json.dumps(prepared.items)
        assert secret not in dump
        assert email not in dump
        persisted_judge.extend(prepared.items)
        return len(prepared.items), len(persisted_judge)

    judge_res = legacy_import.cutover_legacy_judge_state(
        store, org_id, judge_file, persist_and_verify_fn=persist_judge
    )
    assert judge_res.status == "completed"
    assert judge_res.expected_count == 1
    assert not judge_file.exists()
    assert len(persisted_judge) == 1
    assert "unallowed_top" not in persisted_judge[0]
    assert "extra_secret" not in persisted_judge[0]["running"]
    assert audit_redact.REDACTED_SECRET in persisted_judge[0]["running"]["reason"]
    assert audit_redact.REDACTED_PII in persisted_judge[0]["running"]["starter_name"]
    assert legacy_import.cutover_legacy_judge_state(
        store, org_id, judge_file, persist_and_verify_fn=persist_judge
    ).status == "already_completed"
