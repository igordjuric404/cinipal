"""M06-05: each outbound integration call writes one `integration_call` audit row. Fake transport, no network."""

import hashlib
import io
import json
import os
import urllib.error
import uuid
from unittest.mock import MagicMock

import pytest
from app import flow as flow_mod
from app import judge, outbound
from app.actions import ActionState, transition
from app.eventlog import EventLog
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, migrate, proposals
from app.store import audit as store_audit
from conftest import enable_fix_writes

pytestmark = pytest.mark.usefixtures("approvers")

URL = "http://orders-sync:8080/admin/fix/rebuild-price-cache"
BODY = b'{"note": "body-content-marker"}'


class FakeResponse(io.BytesIO):
    def __init__(self, status=200, body=b""):
        super().__init__(body)
        self.status = status


class FakeTransport:
    def __init__(self, result=None):
        self.result = result or FakeResponse()
        self.requests = []

    def __call__(self, req, timeout):
        self.requests.append(req)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m06-05-{uuid.uuid4()}")["org_id"]


def rows(store, org_id=DEFAULT_ORG_ID):
    return store_audit.list_audit_events(store, org_id, activity_type="integration_call")


def http_error(status):
    return urllib.error.HTTPError(URL, status, "refused", {}, io.BytesIO(b"response-marker"))


def call(url=URL, result=None, **kwargs):
    """Make one call on a new store. Returns (row, exception or None)."""
    store, raised = MemoryStore(), None
    client = outbound.OutboundClient(store, DEFAULT_ORG_ID, transport=FakeTransport(result))
    try:
        client.request("POST", url, integration_key="orders-sync", **kwargs)
    except Exception as e:
        raised = e
    (row,) = rows(store)
    return row, raised


def test_call_writes_one_row_with_body_size_and_hash_only(world):
    store, org_id = world
    transport = FakeTransport(FakeResponse(200, b"response-marker"))
    client = outbound.OutboundClient(store, org_id, transport=transport)
    resp = client.request(
        "POST", URL, body=BODY, headers={"Authorization": "Bearer header-marker-value"},
        integration_key="orders-sync", action_id="prop-1", incident_id="C1", read_body=True,
    )
    assert (resp.status, resp.body) == (200, b"response-marker")
    assert transport.requests[0].data == BODY
    (row,) = rows(store, org_id)
    assert (row["integration_key"], row["action_id"], row["incident_id"]) == ("orders-sync", "prop-1", "C1")
    payload = dict(row["payload"])
    assert isinstance(payload.pop("duration_ms"), int)
    assert payload == {
        "type": "integration_call", "audit": True, "method": "POST", "url": URL,
        "request_body_bytes": len(BODY), "request_body_sha256": hashlib.sha256(BODY).hexdigest(),
        "status": 200, "outcome": "success",
    }
    assert "marker" not in json.dumps(row)


def test_call_without_body():
    row, _ = call()
    assert row["payload"]["request_body_bytes"] == 0
    assert row["payload"]["request_body_sha256"] == hashlib.sha256(b"").hexdigest()


@pytest.mark.parametrize("url,stored", [
    ("https://h.example/v1/q?token=abc&sig=xyz#frag", "https://h.example/v1/q"),
    ("https://user:pw@h.example:8443/v1", "https://h.example:8443/v1"),
    ("http://[::1]:8080/a?b=c", "http://[::1]:8080/a"),
    ("https://h.example/hook/xoxb-123456-abcdef", "https://h.example/hook/[redacted]"),
    ("https://h.example/users/jo%40example.com/x", "https://h.example/users/[pii]/x"),
    ("https://h.example/a%2Fb%20c", "https://h.example/a%2Fb%20c"),
    ("http://h.example:bad/a?token=abc", "[invalid url]"),
])
def test_stored_url(url, stored):
    row, _ = call(url)
    assert row["payload"]["url"] == stored


@pytest.mark.parametrize("status", [302, 400, 503])
def test_http_error_status_is_returned_with_outcome_error(status):
    row, raised = call(result=http_error(status))
    assert raised is None
    assert (row["payload"]["status"], row["payload"]["outcome"]) == (status, "error")


def test_transport_error_is_raised_and_stored_redacted():
    error = urllib.error.URLError("refused for xoxb-123456-abcdef and jo@example.com")
    row, raised = call(result=error)
    assert raised is error
    payload = row["payload"]
    assert payload["outcome"] == "error"
    assert "status" not in payload
    assert "refused for [redacted] and [pii]" in payload["error"]


@pytest.mark.parametrize("url", [
    "https://h.example/v1?sig=queryvalue",
    "https://someuser:somepass@h.example/v1",
])
def test_error_that_quotes_the_url_does_not_leak_it(url):
    row, _ = call(url, result=ValueError(f"cannot open {url}"))
    stored = json.dumps(row)
    assert "cannot open" in stored
    assert not any(secret in stored for secret in ("queryvalue", "someuser", "somepass"))


def test_audit_write_failure_does_not_hide_the_result(monkeypatch, capsys):
    monkeypatch.setattr(store_audit, "insert_audit_events", MagicMock(side_effect=RuntimeError("db down")))
    client = outbound.OutboundClient(MemoryStore(), DEFAULT_ORG_ID, transport=FakeTransport())
    assert client.request("POST", URL, integration_key="orders-sync").status == 200
    assert "audit row not written: db down" in capsys.readouterr().out


def test_redirects_are_not_followed():
    assert outbound._NoRedirect().redirect_request(None, None, 302, "", {}, "http://other/") is None


@pytest.mark.parametrize("result,outcome,status", [
    (FakeResponse(200, b'{"result":"applied"}'), "success", 200),
    (http_error(500), "error", 500),
    (urllib.error.URLError("connection refused"), "error", None),
])
def test_execute_records_the_orders_sync_call(monkeypatch, result, outcome, status):
    store = MemoryStore()
    enable_fix_writes(store)
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store)
    transport = FakeTransport(result)
    flow.outbound = outbound.OutboundClient(store, DEFAULT_ORG_ID, transport=transport)
    flow.agent_turn = MagicMock(return_value=None)
    fix = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {}, "reason": "r"}
    plan = {"action": "rebuild_price_cache", "service": "orders-sync", "path": "rebuild-price-cache", "params": {}}
    row = proposals.create_proposal(
        store, DEFAULT_ORG_ID, proposal_id="prop-1", investigation_id=str(uuid.uuid4()), slack_channel_id="C1", slack_ts="1.1",
        action=fix["action"], target=fix["target"], params={}, reason="r",
    )
    assert transition(store, row, ActionState.RUNNING, "U1", "approved")
    flow.execute("C1", {"fix": fix, "plan": plan, "ts": "1.1", "channel": "C1"}, "prop-1", "U1")

    (req,) = transport.requests
    assert (req.get_header("X-approved-by"), req.get_header("X-proposal-id")) == ("U1", "prop-1")
    (row,) = rows(store)
    assert (row["action_id"], row["incident_id"], row["integration_key"]) == ("prop-1", "C1", "orders-sync")
    payload = row["payload"]
    assert (payload["audit"], payload["method"], payload["url"]) == (True, "POST", URL)
    assert (payload["request_body_bytes"], payload["outcome"], payload.get("status")) == (2, outcome, status)
    assert flow.agent_turn.called == (outcome == "success")


def test_judge_calls_are_recorded(monkeypatch, tmp_path):
    monkeypatch.setattr(outbound, "_open", lambda req, timeout: FakeResponse(200, b'{"faults": [{"kind": "k"}]}'))
    log = EventLog(store=MemoryStore())
    button = judge.JudgeButton(MagicMock(), "UBOT", "BBOT", log, state_path=str(tmp_path / "judge.json"))
    assert button.fault_count("http://orders-sync:8080/admin/state") == 1
    assert button.post("http://orders-sync:8080/admin/reset", None) == 200
    assert [r["payload"]["method"] for r in rows(log.store)] == ["GET", "POST"]
