"""M13-06: Postmortem template skill, schema, grounding check, and approval save path.
M10-10: the postmortem draft turn: record grounding, template order, renderer, proposal."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from app import flow as flow_mod
from app import kb, postmortem, postmortem_check
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, events, knowledge, knowledge_proposals
from conftest import ROOT

NOW = datetime(2026, 12, 25, 18, 0, 0, tzinfo=timezone.utc)

REQUIRED_TEMPLATE_SECTIONS = (
    "## Summary",
    "## Impact",
    "## Timeline",
    "## Root cause chain",
    "## Detection",
    "## What went well",
    "## Follow-up",
    "## Suggested alerts",
    "## Suggested tests",
)


def _sample_draft(title: str = "Stale price cache after supplier timeout") -> dict:
    return {
        "skill_id": "postmortem",
        "title": title,
        "summary": "Supplier timeout left price cache stale for 14 minutes.",
        "impact": "Checkout displayed outdated prices for orders-sync.",
        "timeline": [
            {"time": "2026-12-25T17:40:00Z", "event": "StalePrices alert fired", "evidence_ref": "ev-1"},
            {"time": "2026-12-25T17:54:00Z", "event": "Cache rebuilt and alert cleared", "evidence_ref": "ev-2"},
        ],
        "root_cause_chain": [
            {"step": "Supplier API timed out during sync", "evidence_ref": "ev-1"},
            {"step": "price_cache_age_seconds exceeded 300s threshold", "evidence_ref": "ev-2"},
        ],
        "detection": "Grafana StalePrices rule fired at 17:40Z.",
        "what_went_well": ["Automated root-cause triage identified the cache within 2 minutes."],
        "follow_up": ["Add circuit-breaker fallback on supplier sync."],
        "suggested_alerts": [
            {
                "name": "PriceCacheAgeHigh",
                "expression": 'max by (service) (price_cache_age_seconds{service="orders-sync"}) > 180',
                "why": "Warn before customer-visible 300s staleness.",
                "evidence_ref": "ev-2",
            },
            {
                "name": "HallucinatedMetricAlert",
                "expression": "rate(nonexistent_phantom_counter_total[5m]) > 0",
                "why": "Invented metric not present in evidence.",
                "evidence_ref": "ev-2",
            },
            {
                "name": "UnknownRefAlert",
                "expression": "price_cache_age_seconds > 120",
                "why": "Points to an evidence ref that does not exist.",
                "evidence_ref": "ev-99",
            },
        ],
        "suggested_tests": [
            {
                "description": "Verify orders-sync falls back cleanly when supplier sync times out.",
                "evidence_ref": "ev-1",
            },
            {
                "description": "Unrelated test pointing to unknown ref.",
                "evidence_ref": "ev-404",
            },
        ],
    }


def test_skill_and_template_files_exist_with_all_required_sections():
    skill = ROOT / "kb" / "skills" / "postmortem" / "SKILL.md"
    tmpl = ROOT / "kb" / "skills" / "postmortem" / "template.md"
    assert skill.is_file()
    assert tmpl.is_file()

    skill_text = skill.read_text()
    assert kb.front_matter(skill_text).get("id") == "postmortem"

    tmpl_text = tmpl.read_text()
    assert kb.front_matter(tmpl_text).get("skill") == "postmortem"
    for heading in REQUIRED_TEMPLATE_SECTIONS:
        assert heading in tmpl_text, f"missing required section {heading!r}"


def test_postmortem_schema_requires_suggested_alerts_tests_and_evidence_refs():
    schema_path = ROOT / "agent" / "schema-postmortem.json"
    schema = json.loads(schema_path.read_text())

    assert "suggested_alerts" in schema["required"]
    assert "suggested_tests" in schema["required"]
    assert schema["properties"]["skill_id"]["const"] == "postmortem"

    alert_req = set(schema["properties"]["suggested_alerts"]["items"]["required"])
    assert {"name", "expression", "why", "evidence_ref"}.issubset(alert_req)

    test_req = set(schema["properties"]["suggested_tests"]["items"]["required"])
    assert {"description", "evidence_ref"}.issubset(test_req)


def test_postmortem_check_drops_ungrounded_alerts_and_tests_and_keeps_grounded_ones():
    evidence = [
        {"id": "ev-1", "text": "Loki: service=orders-sync supplier sync timed out after 30s"},
        {"id": "ev-2", "text": "Prom: price_cache_age_seconds{service=\"orders-sync\"} = 412"},
    ]
    result = postmortem_check.filter_postmortem(_sample_draft(), evidence)

    kept_alerts = result["draft"]["suggested_alerts"]
    dropped_alerts = result["dropped_alerts"]
    assert [a["name"] for a in kept_alerts] == ["PriceCacheAgeHigh"]
    assert {a["name"] for a in dropped_alerts} == {"HallucinatedMetricAlert", "UnknownRefAlert"}

    kept_tests = result["draft"]["suggested_tests"]
    dropped_tests = result["dropped_tests"]
    assert len(kept_tests) == 1
    assert kept_tests[0]["evidence_ref"] == "ev-1"
    assert len(dropped_tests) == 1
    assert dropped_tests[0]["evidence_ref"] == "ev-404"


def test_approval_writes_postmortem_and_discard_or_no_click_writes_nothing(tmp_path):
    draft = _sample_draft()

    no_click = postmortem_check.handle_postmortem_decision(
        None, "inc-0001-stale", draft, NOW, kb_dir=str(tmp_path),
    )
    assert no_click["saved"] is False
    assert not (tmp_path / "postmortems").exists()

    discarded = postmortem_check.handle_postmortem_decision(
        "discard", "inc-0001-stale", draft, NOW, kb_dir=str(tmp_path),
    )
    assert discarded["saved"] is False
    assert not (tmp_path / "postmortems").exists()

    approved = postmortem_check.handle_postmortem_decision(
        "approve", "inc-0001-stale", draft, NOW, kb_dir=str(tmp_path),
    )
    assert approved == {"saved": True, "path": "postmortems/inc-0001-stale.md", "skill_id": "postmortem"}
    saved_file = tmp_path / "postmortems" / "inc-0001-stale.md"
    assert saved_file.is_file()
    content = saved_file.read_text()
    assert kb.front_matter(content)["skill"] == "postmortem"
    for heading in REQUIRED_TEMPLATE_SECTIONS:
        assert heading in content


def test_two_postmortems_reuse_single_postmortem_skill_id(tmp_path):
    first = postmortem_check.handle_postmortem_decision(
        "approve", "inc-0001-prices", _sample_draft("Incident 1"), NOW, kb_dir=str(tmp_path),
    )
    second = postmortem_check.handle_postmortem_decision(
        "approve", "inc-0002-queue", _sample_draft("Incident 2"), NOW, kb_dir=str(tmp_path),
    )
    assert first["skill_id"] == "postmortem"
    assert second["skill_id"] == "postmortem"

    fm1 = kb.front_matter((tmp_path / first["path"]).read_text())
    fm2 = kb.front_matter((tmp_path / second["path"]).read_text())
    assert fm1["skill"] == fm2["skill"] == "postmortem"

    # Only one postmortem skill directory exists under kb/skills/
    skill_dirs = [p.name for p in (ROOT / "kb" / "skills").iterdir() if p.is_dir()]
    assert skill_dirs == ["postmortem"]


def test_save_postmortem_rejects_unsafe_id(tmp_path):
    with pytest.raises(ValueError):
        kb.save_postmortem("../escape", "body", NOW, kb_dir=str(tmp_path))


CID = "C0PM"
FIVE = ["## Summary", "## Timeline", "## Five whys", "## Initial analysis comparison", "## Suggested alerts and tests"]


def _store_with_record(fixed: bool = True):
    store = MemoryStore()

    def add(type_, data, minute):
        return events.append_event(
            store, DEFAULT_ORG_ID, incident_id=CID, type_=type_, data=data,
            ts=datetime(2026, 12, 25, 19, minute, 0, tzinfo=timezone(timedelta(hours=2))),
        )["id"]

    ids = {"alert": add("investigate_input", {"alert_rule": "StalePrices"}, 0)}
    ids["rca"] = add("root_cause_posted", {
        "fix_action": "restart", "analysis": {"summary": "Cache is stale", "evidence": ["price_cache_age_seconds 412"]},
    }, 2)
    add("call_attempt", {}, 3)
    if fixed:
        ids["fix"] = add("fix_executed", {"http_status": 200}, 5)
    ids["recovery"] = add("recovery_posted", {"result": {"recovered": True}}, 9)
    return store, ids


def _turn_result(ids: dict) -> dict:
    return {
        "summary": "Prices went stale.",
        "severity": "SEV2",
        "duration": "9 minutes",
        "impact": "Old prices at checkout.",
        "timeline": [
            {"time": "yesterday", "event": "Service recovered", "source": ids["recovery"]},
            {"time": "", "event": "Alert fired", "source": ids["alert"]},
            {"time": "2026-01-01T00:00:00Z", "event": "Invented", "source": "nope"},
        ],
        "five_whys": ["Prices were old.", "The cache did not refresh."],
        "initial_analysis": {
            "root_cause": "Cache is stale", "verdict": "correct", "note": "", "event_id": ids["recovery"],
            "claims": [
                {"claim": "Supplier was down", "verdict": "off", "note": "", "event_id": ids["rca"]},
                {"claim": "Network blip", "verdict": "correct", "note": "", "event_id": "nope"},
                {"claim": "Disk full", "verdict": "maybe", "note": "", "event_id": ids["rca"]},
            ],
        },
        "what_went_well": ["Fast triage."],
        "what_did_not": [],
        "action_items": [{"text": "Add a cache age alert", "owner_suggested": "platform"}],
        "suggested_alerts_tests": [{"kind": "test", "text": "Time out the supplier", "event_id": ids["rca"]}],
        "suggested_alerts": [{"name": "CacheAge", "expression": "price_cache_age_seconds > 180",
                              "why": "Warn early", "evidence_ref": "ev-1"}],
        "suggested_tests": [],
        "extra_sections": [{"heading": "Detection", "text": "The StalePrices rule."}],
    }


def _generate(store, result, **kwargs):
    seen = {}

    def run_turn(input_obj, _investigation_id):
        seen.update(input_obj)
        return {"ok": True, "result": result}

    out = postmortem.generate(store, DEFAULT_ORG_ID, CID, run_turn=run_turn, **kwargs)
    return out, seen


def _headings(markdown: str) -> list[str]:
    return [line for line in markdown.splitlines() if line.startswith("## ")]


def test_draft_is_grounded_in_the_record_and_stored_as_a_proposal_only():
    store, ids = _store_with_record()
    out, seen = _generate(store, _turn_result(ids))
    draft, md = out["draft"], out["markdown"]

    assert set(FIVE) <= set(_headings(md))
    assert {"## Impact", "## What went well", "## What did not go well"} <= set(_headings(md))
    assert [x["time"] for x in draft["timeline"]] == ["2026-12-25T17:00:00Z", "2026-12-25T17:09:00Z"]
    assert "Invented" not in md

    analysis = draft["initial_analysis"]
    points = [analysis, *analysis["claims"]]
    assert [p["verdict"] for p in points] == ["correct", "off", "lacking_visibility", "lacking_visibility"]
    assert all(p["event_id"] in ids.values() for p in points)
    for point in points:
        assert f"(event `{point['event_id']}`)" in md

    assert "suggested owner: platform" in md
    assert "Fix applied: none recorded" not in md
    assert "Time out the supplier" in md and "CacheAge" in md
    assert "Severity: SEV2" in md and "Duration: 9 minutes" in md
    assert "call_attempt" not in seen["channel_record"]
    assert "price_cache_age_seconds 412" in seen["initial_investigation"]

    stored = knowledge_proposals.get_proposal(store, DEFAULT_ORG_ID, out["proposal"]["id"])
    assert (stored["kind"], stored["state"], stored["body"]) == ("postmortem", "proposed", md)
    assert stored["target_path"] == "incidents/postmortem-c0pm.md"
    assert knowledge.get_published_document(store, DEFAULT_ORG_ID, stored["target_path"]) is None


def test_postmortem_is_saved_under_incidents_only_after_approval(tmp_path):
    store, ids = _store_with_record()
    out, _ = _generate(store, _turn_result(ids))
    saved = tmp_path / out["proposal"]["target_path"]
    assert not saved.exists()
    knowledge_proposals.approve_proposal(store, DEFAULT_ORG_ID, out["proposal"]["id"], decided_by="U1")
    knowledge_proposals.publish_proposal(store, DEFAULT_ORG_ID, out["proposal"]["id"], kb_dir=str(tmp_path))
    assert saved.read_text() == out["markdown"]


def test_org_template_skill_sets_headings_and_order():
    store, ids = _store_with_record()
    skills = postmortem.SkillStore(store, DEFAULT_ORG_ID)
    skills.create(
        b"---\nname: org-postmortem\ndescription: Our template\n---\n\n# Title\n\n"
        b"## Timeline\n## Root cause\n## Summary\n## Detection\n## Follow-up\n## Lessons\n"
    )
    out, _ = _generate(store, _turn_result(ids), template_skill="org-postmortem")
    md = out["markdown"]
    assert _headings(md) == [
        "## Timeline", "## Root cause", "## Summary", "## Detection", "## Follow-up", "## Lessons",
    ]
    assert "## Detection\nThe StalePrices rule." in md
    assert "## Lessons\nnone recorded" in md
    assert "Add a cache age alert" in md and "suggested owner" not in md


def test_shared_kb_template_headings_all_map_or_fall_back():
    template = (ROOT / "kb" / "skills" / "postmortem" / "template.md").read_text()
    keys = dict(postmortem.template_sections(template))
    assert [f"## {h}" for h in keys] == list(REQUIRED_TEMPLATE_SECTIONS)
    assert keys["Root cause chain"] == ("whys",)
    assert keys["Suggested alerts"] == ("alerts",)
    assert keys["Suggested tests"] == ("tests",)
    assert keys["Detection"] == ()
    assert dict(postmortem.template_sections("## What went well and not"))["What went well and not"] == (
        "well", "not_well",
    )


def test_record_without_a_fix_says_none_recorded_in_action_items():
    store, ids = _store_with_record(fixed=False)
    out, _ = _generate(store, _turn_result(ids))
    assert "## Action items (with suggested owners)\n- Fix applied: none recorded" in out["markdown"]

    result = {**_turn_result(ids), "action_items": []}
    out, _ = _generate(store, result)
    assert "## Action items (with suggested owners)\nnone recorded" in out["markdown"]
    assert len(_headings(out["markdown"])) == 9


def test_empty_record():
    out, seen = _generate(MemoryStore(), {})
    assert out == {"ok": False, "error": "no channel record and no description"}
    assert seen == {}

    md = postmortem.render(postmortem.ground({}, [], {}, ""), [], None, "empty")
    assert set(FIVE) <= set(_headings(md))
    assert md.count("none recorded") >= 9


def test_failed_turn_stores_nothing():
    store, _ = _store_with_record()
    out = postmortem.generate(store, DEFAULT_ORG_ID, CID, run_turn=lambda *_: {"ok": False, "error": "boom"})
    assert out == {"ok": False, "error": "boom"}
    assert knowledge_proposals.list_proposals(store, DEFAULT_ORG_ID) == []


def test_flow_drafts_through_the_turn_queue_without_posting(monkeypatch):
    store, ids = _store_with_record()
    slack = MagicMock()
    slack.conversations_info.return_value = {"channel": {"name": "inc-0001-staleprices"}}
    flow = Flow(slack, "U_BOT", "B_BOT", EventLog(store=store), store=store)
    turns = []

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout, **kwargs):
        turns.append((cid, turn))
        return {"ok": True, "result": _turn_result(ids)}

    monkeypatch.setattr(flow_mod, "run_turn", fake_run_turn)
    out = flow.draft_postmortem(CID)

    assert turns == [(CID, "postmortem")]
    assert out["markdown"].startswith("# Postmortem: inc-0001-staleprices")
    slack.chat_postMessage.assert_not_called()
    slack.chat_update.assert_not_called()
