"""M10-11: postmortem agreement, mention routing, web request validation, section-only edits."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from api.app import create_app
from api.postmortems import InMemoryPostmortemRepository
from app import flow as flow_mod
from app import postmortem
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, events, knowledge, knowledge_proposals
from control.app import create_app as create_control_app
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.passwords import hash_password
from control.settings import Settings
from control.store import ApiKey, MemoryAuthStore
from conftest import ROOT

NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
CID = "C0PM11"
ORG_ID = DEFAULT_ORG_ID


def _event(type_: str, data: dict | None = None) -> dict:
    return {"id": str(uuid.uuid4()), "type": type_, "data": data or {}, "ts": NOW.isoformat()}


def test_agreement_function_on_recorded_event_lists():
    investigating = [_event("investigate_input"), _event("root_cause_posted"), _event("recovery_posted")]
    assert postmortem.agreed(investigating) is False
    assert postmortem.agreement_reason(investigating) is None

    resolved = investigating + [_event("incident_resolved", {"how": "resolved"})]
    assert postmortem.agreed(resolved) is True
    assert "resolved" in (postmortem.agreement_reason(resolved) or "")

    clicked = investigating + [_event("resolve_clicked", {"source": "resolve_button"})]
    assert postmortem.agreed(clicked) is True
    assert "Resolve" in (postmortem.agreement_reason(clicked) or "")

    archived = investigating + [_event("channel_archived", {"how": "archived"})]
    assert postmortem.agreed(archived) is True

    hang = investigating + [_event("judge_ended", {"how": "hang_timeout"})]
    assert postmortem.agreed(hang) is False


def test_mention_request_and_steering_cap():
    assert postmortem.is_request("please write a postmortem") is True
    assert postmortem.is_request("run the postmortem skill", ["postmortem"]) is True
    assert postmortem.is_request("why did this happen?") is False
    steering = postmortem.steering_text("postmortem focus on the database " + ("x" * 3000))
    assert steering.startswith("focus on the database")
    assert len(steering) == postmortem.STEERING_MAX


def _store_with_record(*, resolved: bool):
    store = MemoryStore()

    def add(type_, data):
        return events.append_event(store, DEFAULT_ORG_ID, incident_id=CID, type_=type_, data=data, ts=NOW)["id"]

    ids = {"alert": add("investigate_input", {"alert_rule": "StalePrices"})}
    ids["rca"] = add("root_cause_posted", {"analysis": {"summary": "Cache is stale"}})
    add("recovery_posted", {"result": {"recovered": True}})
    if resolved:
        add("incident_resolved", {"how": "resolved"})
    return store, ids


def _turn_result(ids: dict) -> dict:
    return {
        "summary": "Prices went stale.",
        "severity": "SEV2",
        "duration": "9 minutes",
        "impact": "Old prices at checkout.",
        "timeline": [{"time": "t", "event": "Alert fired", "source": ids["alert"]}],
        "five_whys": ["Prices were old."],
        "initial_analysis": {
            "root_cause": "Cache is stale", "verdict": "correct", "note": "", "event_id": ids["rca"], "claims": [],
        },
        "what_went_well": ["Fast triage."],
        "what_did_not": [],
        "action_items": [{"text": "Add a cache age alert", "owner_suggested": "platform"}],
        "suggested_alerts_tests": [],
        "suggested_alerts": [],
        "suggested_tests": [],
        "extra_sections": [],
    }


def _flow(store, monkeypatch, ids, turns):
    slack = MagicMock()
    slack.conversations_info.return_value = {"channel": {"name": "inc-0001-staleprices"}}
    slack.chat_postMessage.return_value = {"ts": "9.9"}
    flow = Flow(slack, "U_BOT", "B_BOT", EventLog(store=store), store=store)
    flow.summary_ts[CID] = "1.1"

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout, **kwargs):
        turns.append((turn, dict(input_obj)))
        if turn == postmortem.EDIT_TURN:
            return {"ok": True, "result": {"section": input_obj.get("section") or "Summary",
                                           "text": "Rewritten section only."}}
        return {"ok": True, "result": _turn_result(ids)}

    monkeypatch.setattr(flow_mod, "run_turn", fake_run_turn)
    monkeypatch.setattr(flow, "start", lambda target, *args: target(*args))
    return flow, slack


def test_mention_before_resolution_says_not_resolved_and_runs_no_turn(monkeypatch):
    store, ids = _store_with_record(resolved=False)
    turns: list = []
    flow, slack = _flow(store, monkeypatch, ids, turns)
    flow.on_mention({"channel": CID, "ts": "2.2", "user": "U1", "text": "<@U_BOT> postmortem"}, "test")
    assert turns == []
    posted = " ".join(str(call.kwargs.get("text") or "") for call in slack.chat_postMessage.call_args_list)
    updated = " ".join(str(call.kwargs.get("text") or "") for call in slack.chat_update.call_args_list)
    assert "not resolved yet" in posted or "not resolved yet" in updated
    assert knowledge_proposals.list_proposals(store, DEFAULT_ORG_ID, kind="postmortem") == []


def test_mention_after_resolution_uses_steering_and_posts_a_proposed_draft(monkeypatch):
    store, ids = _store_with_record(resolved=True)
    turns: list = []
    flow, slack = _flow(store, monkeypatch, ids, turns)
    flow.on_mention(
        {"channel": CID, "ts": "2.3", "user": "U1", "text": "<@U_BOT> postmortem focus on the cache"},
        "test",
    )
    assert turns and turns[0][0] == "postmortem"
    assert "focus on the cache" in (turns[0][1].get("description") or turns[0][1].get("steering") or "")
    rows = knowledge_proposals.list_proposals(store, DEFAULT_ORG_ID, kind="postmortem")
    assert len(rows) == 1
    assert rows[0]["state"] == "proposed"
    assert knowledge.get_published_document(store, DEFAULT_ORG_ID, rows[0]["target_path"]) is None
    texts = [call.kwargs.get("text") or "" for call in slack.chat_postMessage.call_args_list]
    assert any("requested" in text or "Postmortem draft" in text for text in texts)


def test_proactive_trigger_posts_when_agreed_and_posts_nothing_while_investigating(monkeypatch):
    store, ids = _store_with_record(resolved=False)
    turns: list = []
    flow, slack = _flow(store, monkeypatch, ids, turns)
    assert flow.maybe_post_postmortem(CID) is None
    assert turns == []
    slack.chat_postMessage.assert_not_called()

    events.append_event(store, DEFAULT_ORG_ID, incident_id=CID, type_="incident_resolved",
                        data={"how": "resolved"}, ts=NOW)
    posted = flow.maybe_post_postmortem(CID)
    assert posted is not None
    assert posted["state"] == "proposed"
    texts = " ".join(call.kwargs.get("text") or "" for call in slack.chat_postMessage.call_args_list)
    blocks = " ".join(
        str(block.get("text", {}).get("text") or "")
        for call in slack.chat_postMessage.call_args_list
        for block in (call.kwargs.get("blocks") or [])
        if isinstance(block, dict)
    )
    assert "because" in texts or "because" in blocks
    assert flow.maybe_post_postmortem(CID)["id"] == posted["id"]


def test_follow_up_edit_rewrites_only_the_named_section_and_keeps_the_old_version(monkeypatch):
    store, ids = _store_with_record(resolved=True)
    turns: list = []
    flow, _slack = _flow(store, monkeypatch, ids, turns)
    created = flow.draft_postmortem(CID)
    original = created["markdown"]
    proposal_id = created["proposal"]["id"]
    edited = flow.edit_postmortem(proposal_id, "please expand the Timeline", cid=CID, post=False)
    assert edited["ok"] is True
    assert edited["section"] == "Timeline"
    assert edited["version"] == 2
    assert "Rewritten section only." in edited["markdown"]
    assert postmortem.section_body(edited["markdown"], "Summary") == postmortem.section_body(original, "Summary")
    stored = knowledge_proposals.get_proposal(store, DEFAULT_ORG_ID, proposal_id)
    assert stored["state"] == "proposed"
    assert postmortem.version_body(stored, 1) == original
    assert stored["body"] == edited["markdown"]
    assert knowledge.get_published_document(store, DEFAULT_ORG_ID, stored["target_path"]) is None


def test_thread_follow_up_edits_only_when_the_draft_thread_names_a_section(monkeypatch):
    store, ids = _store_with_record(resolved=True)
    turns: list = []
    flow, _slack = _flow(store, monkeypatch, ids, turns)
    posted = flow.maybe_post_postmortem(CID)
    assert posted is not None
    turns.clear()
    flow.on_investigation_reply({
        "channel": CID, "thread_ts": "10.1", "ts": "10.2", "user": "U1",
        "text": "please expand the Timeline",
    })
    assert turns == []
    flow.on_investigation_reply({
        "channel": CID, "thread_ts": "1.1", "ts": "1.2", "user": "U1",
        "text": "please expand the Timeline",
    })
    assert turns and turns[0][0] == postmortem.EDIT_TURN
    stored = knowledge_proposals.get_proposal(store, DEFAULT_ORG_ID, posted["id"])
    assert stored["state"] == "proposed"
    assert postmortem.version_body(stored, 1)
    assert stored["metadata"]["version"] == 2


def _api_client():
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "oncall@example.com", "pw", role="admin")
    plain = generate_api_key("personal")
    auth_store.add_api_key(ApiKey(
        id=str(uuid.uuid4()), org_id=ORG_ID, kind="personal", owner_user_id=user.id,
        prefix=key_prefix(plain), key_hash=hash_api_key(plain), created_by=user.id, created_at=NOW,
    ))
    app = create_app(auth_store=auth_store, postmortem_repo=InMemoryPostmortemRepository(), org_id=ORG_ID)
    return TestClient(app), plain


def test_web_request_validation_on_the_public_api():
    client, key = _api_client()
    hdr = {"Authorization": f"Bearer {key}"}
    neither = client.post("/api/v1/postmortems", headers=hdr, json={})
    assert neither.status_code == 400
    assert neither.json()["error"]["code"] == "invalid_argument"

    only_desc = client.post("/api/v1/postmortems", headers=hdr, json={"description": "stale prices"})
    assert only_desc.status_code == 200
    assert only_desc.json()["state"] == "proposed"

    only_link = client.post("/api/v1/postmortems", headers=hdr, json={
        "channel_url": "https://example.slack.com/archives/C0PM11ABC",
    })
    assert only_link.status_code == 200
    both = client.post("/api/v1/postmortems", headers=hdr, json={
        "description": "stale prices",
        "channel_url": "https://example.slack.com/archives/C0PM11ABC",
    })
    assert both.status_code == 200
    draft_id = both.json()["id"]
    edited = client.post(f"/api/v1/postmortems/{draft_id}/edit", headers=hdr, json={"instruction": "Timeline"})
    assert edited.status_code == 200
    assert edited.json()["state"] == "proposed"
    assert edited.json()["version"] == 2
    fetched = client.get(f"/api/v1/postmortems/{draft_id}", headers=hdr)
    assert fetched.json()["versions"][0]["version"] == 1


def test_web_request_validation_on_the_control_session(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_control_app(settings, store, DEFAULT_ORG_ID)
    drafts: dict[str, dict] = {}

    def runner(action, payload, _user):
        if action == "create":
            pid = str(uuid.uuid4())
            body = f"# Postmortem\n\n## Summary\n{payload.get('description') or payload.get('channel_id')}\n"
            drafts[pid] = {"id": pid, "state": "proposed", "kind": "postmortem", "body": body,
                           "version": 1, "versions": [{"version": 1, "body": body}]}
            return drafts[pid]
        if action == "get":
            return drafts[payload["id"]]
        row = drafts[payload["id"]]
        version = row["version"] + 1
        body = row["body"] + f"\n{payload['instruction']}\n"
        row.update(body=body, version=version, versions=row["versions"] + [{"version": version, "body": body}])
        return row

    app.state.postmortem_runner = runner
    store.create_local_user(DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member")
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    login = client.post("/auth/local/login", json={"email": "member@example.test", "password": "member-pass-1234"},
                        headers={"X-CSRF-Token": csrf})
    assert login.status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    headers = {"X-CSRF-Token": csrf}

    neither = client.post("/api/v1/postmortems", json={}, headers=headers)
    assert neither.status_code == 400
    desc = client.post("/api/v1/postmortems", json={"description": "stale prices"}, headers=headers)
    assert desc.status_code == 200 and desc.json()["state"] == "proposed"
    link = client.post("/api/v1/postmortems", json={"channel_url": "https://slack.com/archives/C0PM11ABC"},
                       headers=headers)
    assert link.status_code == 200
    both = client.post("/api/v1/postmortems", json={
        "description": "stale prices", "channel_url": "https://slack.com/archives/C0PM11ABC",
    }, headers=headers)
    assert both.status_code == 200
    edited = client.post(f"/api/v1/postmortems/{both.json()['id']}/edit", json={"instruction": "explain Timeline"},
                         headers=headers)
    assert edited.status_code == 200
    assert edited.json()["state"] == "proposed"
    assert edited.json()["versions"][0]["body"]


def test_draft_message_has_approve_and_edit_and_stays_a_draft():
    text, blocks = postmortem.draft_message(
        {"id": "p1", "body": "# Postmortem\n\n## Summary\nHi\n", "metadata": {"version": 1}},
        reason="Posting a postmortem draft because the incident was marked resolved.",
    )
    assert "because" in blocks[0]["text"]["text"]
    actions = blocks[-1]["elements"]
    assert [b["text"]["text"] for b in actions] == ["Approve", "Edit"]
    assert "Approve" in text
    source = (ROOT / "connector" / "app" / "postmortem.py").read_text()
    assert "save_postmortem" not in source
