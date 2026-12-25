"""Unit tests for M05-01: generic alert webhook ingestion, auth, templates, dedupe, and redaction."""

from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID, MemoryStore, investigations as inv_repo
from control.app import create_app
from control.ingest.alerts import (
    GRAFANA_TEMPLATE,
    AlertTemplateError,
    RedactingAccessLogFormatter,
    redact_query_token,
    redact_raw_payload,
    render_alert_payload,
)
from control.ingest.store import (
    MemoryAlertStore,
    generate_ingest_token,
    hash_ingest_token,
    verify_ingest_token,
)
from control.settings import Settings
from control.store import MemoryAuthStore

ROOT = Path(__file__).resolve().parent.parent


def _make_client(tmp_path: Path, *, on_alert_ingested=None):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    auth_store = MemoryAuthStore()
    alert_store = MemoryAlertStore()
    app = create_app(
        settings,
        auth_store,
        DEFAULT_ORG_ID,
        alert_store=alert_store,
        on_alert_ingested=on_alert_ingested,
    )
    return TestClient(app, base_url=settings.public_url), alert_store, auth_store.db


def test_migration_0501_schema_and_org_scope() -> None:
    sql = (ROOT / "db" / "migrations" / "0501_alert_webhooks.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    assert "create table if not exists alert_connections" in lowered
    assert "create table if not exists alerts" in lowered
    assert "token_hash text not null" in lowered
    assert "token_ref uuid references secrets(id)" in lowered
    assert "unique (org_id, connection_id, fingerprint, action, alert_time)" in lowered
    assert "'generic', 'sentry', 'grafana', 'cloudwatch', 'poller'" in lowered
    assert "'fire', 'warn', 'resolve'" in lowered


def test_salted_token_hashing_and_verification() -> None:
    token = generate_ingest_token()
    h1 = hash_ingest_token(token)
    h2 = hash_ingest_token(token)
    assert h1 != h2  # per-row random salt
    assert token not in h1
    assert verify_ingest_token(token, h1) is True
    assert verify_ingest_token(token, h2) is True
    assert verify_ingest_token(token + "x", h1) is False
    assert verify_ingest_token("", h1) is False
    assert verify_ingest_token(None, h1) is False
    assert verify_ingest_token(token, "bad-format") is False


def test_webhook_bearer_and_query_auth_and_401_empty_body(tmp_path: Path) -> None:
    client, alert_store, _ = _make_client(tmp_path)
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="generic-hook",
        kind="generic",
        token_hash=hash_ingest_token(token),
    )

    payload_1 = {
        "id": "evt-1",
        "time": "2026-12-25T10:00:00Z",
        "action": "fire",
        "labels": {"alertname": "HighLatency", "service": "orders-sync"},
    }
    resp = client.post(
        f"/hooks/alerts/{conn.id}",
        json=payload_1,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["stored"] == 1
    assert body["duplicates"] == 0

    payload_2 = {
        "id": "evt-2",
        "time": "2026-12-25T10:05:00Z",
        "action": "resolve",
        "labels": {"alertname": "HighLatency"},
    }
    resp_q = client.post(f"/hooks/alerts/{conn.id}?token={token}", json=payload_2)
    assert resp_q.status_code == 200
    assert resp_q.json()["stored"] == 1

    # Wrong bearer, wrong query, missing token, unknown connection -> 401 with empty body.
    for url, headers in (
        (f"/hooks/alerts/{conn.id}", {}),
        (f"/hooks/alerts/{conn.id}", {"Authorization": "Bearer wrong-token"}),
        (f"/hooks/alerts/{conn.id}?token=wrong-token", {}),
        ("/hooks/alerts/00000000-0000-4000-8000-000000009999", {"Authorization": f"Bearer {token}"}),
    ):
        bad = client.post(url, json=payload_1, headers=headers)
        assert bad.status_code == 401
        assert bad.text == ""

    # Disabled connection -> 401 with empty body.
    alert_store.disable_connection(DEFAULT_ORG_ID, conn.id)
    disabled_resp = client.post(
        f"/hooks/alerts/{conn.id}",
        json=payload_1,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert disabled_resp.status_code == 401
    assert disabled_resp.text == ""

    stored = alert_store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
    assert len(stored) == 2


def test_template_rendering_all_three_actions_and_warn_rule() -> None:
    template = {
        "id": "alert.uid",
        "time": "alert.occurred_at",
        "action": "alert.state",
        "fingerprint": "alert.dedupe_key",
        "action_map": {"firing": "fire", "resolved": "resolve"},
        "warn_if": [{"path": "alert.labels.severity", "equals": "warning"}],
        "labels": "alert.labels",
        "annotations": "alert.annotations",
    }

    fire_res = render_alert_payload(
        {
            "alert": {
                "uid": "a-1",
                "dedupe_key": "fp-1",
                "occurred_at": "2026-12-25T11:00:00Z",
                "state": "firing",
                "labels": {"severity": "critical", "service": "orders-sync"},
                "annotations": {"summary": "Error rate high"},
            }
        },
        template,
    )
    assert len(fire_res) == 1
    assert fire_res[0].action == "fire"
    assert fire_res[0].source_id == "a-1"
    assert fire_res[0].fingerprint == "fp-1"

    warn_res = render_alert_payload(
        {
            "alert": {
                "uid": "a-2",
                "dedupe_key": "fp-2",
                "occurred_at": "2026-12-25T11:01:00+00:00",
                "state": "firing",
                "labels": {"severity": "warning", "service": "orders-sync"},
            }
        },
        template,
    )
    assert len(warn_res) == 1
    assert warn_res[0].action == "warn"

    resolve_res = render_alert_payload(
        {
            "alert": {
                "uid": "a-3",
                "dedupe_key": "fp-2",
                "occurred_at": "2026-12-25T11:10:00Z",
                "state": "resolved",
                "labels": {"severity": "warning"},
            }
        },
        template,
    )
    assert len(resolve_res) == 1
    assert resolve_res[0].action == "resolve"


def test_template_missing_fields_returns_422_naming_fields(tmp_path: Path) -> None:
    client, alert_store, _ = _make_client(tmp_path)
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="strict-hook",
        kind="generic",
        token_hash=hash_ingest_token(token),
    )
    headers = {"Authorization": f"Bearer {token}"}

    # Missing id
    r1 = client.post(
        f"/hooks/alerts/{conn.id}",
        json={"time": "2026-12-25T12:00:00Z", "action": "fire"},
        headers=headers,
    )
    assert r1.status_code == 422
    assert r1.json()["missing_fields"] == ["id"]
    assert "id" in r1.json()["error"]["message"]

    # Bad ISO time
    r2 = client.post(
        f"/hooks/alerts/{conn.id}",
        json={"id": "a1", "time": "not-a-timestamp", "action": "fire"},
        headers=headers,
    )
    assert r2.status_code == 422
    assert r2.json()["missing_fields"] == ["time"]
    assert "time" in r2.json()["error"]["message"]

    # Disallowed action
    r3 = client.post(
        f"/hooks/alerts/{conn.id}",
        json={"id": "a1", "time": "2026-12-25T12:00:00Z", "action": "explode"},
        headers=headers,
    )
    assert r3.status_code == 422
    assert r3.json()["missing_fields"] == ["action"]
    assert "action" in r3.json()["error"]["message"]

    # All three missing
    r4 = client.post(f"/hooks/alerts/{conn.id}", json={}, headers=headers)
    assert r4.status_code == 422
    assert r4.json()["missing_fields"] == ["id", "time", "action"]

    assert alert_store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id) == []


def test_duplicate_delivery_stores_no_second_row(tmp_path: Path) -> None:
    seen_callbacks = []
    client, alert_store, _ = _make_client(tmp_path, on_alert_ingested=seen_callbacks.append)
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="dedupe-hook",
        kind="generic",
        token_hash=hash_ingest_token(token),
    )
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "id": "src-42",
        "fingerprint": "fp-42",
        "time": "2026-12-25T12:30:00Z",
        "action": "fire",
        "labels": {"alertname": "StalePrices"},
    }

    r1 = client.post(f"/hooks/alerts/{conn.id}", json=payload, headers=headers)
    r2 = client.post(f"/hooks/alerts/{conn.id}", json=payload, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["stored"] == 1
    assert r1.json()["duplicates"] == 0
    assert r2.status_code == 200
    assert r2.json()["stored"] == 0
    assert r2.json()["duplicates"] == 1
    assert r2.json()["alerts"][0]["duplicate"] is True

    rows = alert_store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
    assert len(rows) == 1
    assert len(seen_callbacks) == 1


def test_grafana_builtin_template_and_investigation_association(tmp_path: Path) -> None:
    submitted = []
    client, alert_store, db = _make_client(tmp_path, on_alert_ingested=submitted.append)
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="grafana-demo",
        kind="grafana",
        template=GRAFANA_TEMPLATE,
        token_hash=hash_ingest_token(token),
    )
    grafana_payload = {
        "alerts": [
            {
                "status": "firing",
                "fingerprint": "abc123def",
                "startsAt": "2026-12-25T13:00:00Z",
                "endsAt": "0001-01-01T00:00:00Z",
                "labels": {"alertname": "StalePrices", "service": "orders-sync", "severity": "critical"},
                "annotations": {"summary": "stale price ratio > 0.2"},
            },
            {
                "status": "firing",
                "fingerprint": "warn999",
                "startsAt": "2026-12-25T13:00:05Z",
                "labels": {"alertname": "QueueWarm", "severity": "warning"},
            },
        ]
    }
    resp = client.post(
        f"/hooks/alerts/{conn.id}",
        json=grafana_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["received"] == 2
    assert data["stored"] == 2
    assert data["alerts"][0]["action"] == "fire"
    assert data["alerts"][0]["investigation_id"] is not None
    assert data["alerts"][1]["action"] == "warn"
    assert data["alerts"][1]["investigation_id"] is None

    # Investigation was associated BEFORE on_alert_ingested callback ran.
    assert submitted[0].investigation_id == data["alerts"][0]["investigation_id"]
    inv = inv_repo.get_investigation(db, DEFAULT_ORG_ID, submitted[0].investigation_id)
    assert inv is not None
    assert inv["alert_record_id"] == submitted[0].id
    assert inv["trigger_source"] == "alert"

    # Resolving the firing alert links back to the same investigation_id.
    resolve_resp = client.post(
        f"/hooks/alerts/{conn.id}",
        json={
            "alerts": [
                {
                    "status": "resolved",
                    "fingerprint": "abc123def",
                    "startsAt": "2026-12-25T13:05:00Z",
                    "labels": {"alertname": "StalePrices", "severity": "critical"},
                }
            ]
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["alerts"][0]["action"] == "resolve"
    assert resolve_resp.json()["alerts"][0]["investigation_id"] == submitted[0].investigation_id


def test_raw_payload_redaction() -> None:
    raw = {
        "id": "a-9",
        "time": "2026-12-25T14:00:00Z",
        "action": "fire",
        "api_key": "super-secret-value",
        "labels": {
            "note": "Authorization: Bearer my-secret-bearer-token-12345",
            "slack": "xoxb-1234567890-abcdefghij",
            "service": "orders-sync",
        },
    }
    cleaned = redact_raw_payload(raw)
    assert cleaned["api_key"] == "[redacted]"
    assert "my-secret-bearer-token-12345" not in cleaned["labels"]["note"]
    assert "xoxb-1234567890-abcdefghij" not in cleaned["labels"]["slack"]
    assert cleaned["labels"]["service"] == "orders-sync"


def test_access_log_formatter_redacts_query_token(tmp_path: Path) -> None:
    formatter = RedactingAccessLogFormatter("%(levelname)s %(message)s")
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='127.0.0.1 - "POST /hooks/alerts/conn-1?foo=1&token=my-top-secret-tok&bar=2 HTTP/1.1" 200',
        args=(),
        exc_info=None,
    )
    formatted = formatter.format(record)
    assert "token=[redacted]" in formatted
    assert "my-top-secret-tok" not in formatted
    assert "foo=1" in formatted
    assert "bar=2" in formatted
    assert redact_query_token("/hooks/alerts/c1?TOKEN=abc123") == "/hooks/alerts/c1?token=[redacted]"

    # Verify live webhook request access log redacts `?token=`.
    client, alert_store, _ = _make_client(tmp_path)
    secret_token = "tok_live_query_secret_987654"
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="log-check",
        kind="generic",
        token_hash=hash_ingest_token(secret_token),
    )
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactingAccessLogFormatter("%(message)s"))
    logger = logging.getLogger("cinipal.control.access")
    logger.addHandler(handler)
    prev_level = logger.level
    logger.setLevel(logging.INFO)
    try:
        resp = client.post(
            f"/hooks/alerts/{conn.id}?token={secret_token}",
            json={"id": "log-1", "time": "2026-12-25T15:00:00Z", "action": "fire"},
        )
        assert resp.status_code == 200
    finally:
        logger.removeHandler(handler)
        logger.setLevel(prev_level)

    logged = stream.getvalue()
    assert "token=[redacted]" in logged
    assert secret_token not in logged


def test_render_alert_payload_rejects_non_dict_payload() -> None:
    with pytest.raises(AlertTemplateError) as exc_info:
        render_alert_payload("not-a-dict", None)
    assert exc_info.value.missing_fields == ("id", "time", "action")


def test_standin_forward_to_control_ingest(monkeypatch) -> None:
    import standin.app as standin_app

    # No env vars -> no-op.
    monkeypatch.delenv("CINIPAL_CONTROL_URL", raising=False)
    monkeypatch.delenv("STANDIN_ALERT_CONNECTION_ID", raising=False)
    monkeypatch.delenv("STANDIN_ALERT_TOKEN", raising=False)
    assert standin_app.forward_to_control_ingest({"alerts": []}) is None

    # Configured -> sends Bearer token to /hooks/alerts/{conn_id}.
    monkeypatch.setenv("CINIPAL_CONTROL_URL", "http://web:3100")
    monkeypatch.setenv("STANDIN_ALERT_CONNECTION_ID", "conn-demo")
    monkeypatch.setenv("STANDIN_ALERT_TOKEN", "demo-tok")

    captured = {}

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"ok": True, "stored": 1}).encode("utf-8")

    def _fake_urlopen(req, timeout=5):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["body"] = json.loads(req.data.decode("utf-8"))
        return _FakeResp()

    with patch("standin.app.urllib.request.urlopen", side_effect=_fake_urlopen):
        out = standin_app.forward_to_control_ingest({"alerts": [{"status": "firing"}]})
    assert out == {"ok": True, "stored": 1}
    assert captured["url"] == "http://web:3100/hooks/alerts/conn-demo"
    assert captured["auth"] == "Bearer demo-tok"
    assert MemoryStore is not None
