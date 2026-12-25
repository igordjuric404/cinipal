"""M13-06: Postmortem template skill, schema, grounding check, and approval save path."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from app import kb, postmortem_check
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
