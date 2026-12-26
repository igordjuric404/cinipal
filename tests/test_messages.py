"""connector/app/messages.py: the fix allowlist and token redaction."""
from app import messages as M


def test_error_message_confirms_no_fix_only_for_a_definitely_unsent_action():
    for outcome, not_sent in ((None, False), ("unknown", False), ("not_applied", False)):
        assert "No fix was run" not in M.error_message("Failed", "detail", outcome=outcome, not_sent=not_sent)[0]
    assert "No fix was run" in M.error_message("Failed", "detail", outcome="not_applied", not_sent=True)[0]


def test_root_cause_keeps_seen_before_and_skill_attribution_with_long_summary():
    _, blocks = M.root_cause_message(
        {"root_cause": {"summary": "x" * M.MAX_SECTION}},
        {"count": 2, "source": "runbooks/queue.md"},
        skill_names=["queue-triage", "check-workers", "queue-triage"],
    )
    text = blocks[0]["text"]["text"]
    assert "*Seen before*: 2 times (`runbooks/queue.md`)" in text
    assert text.count("*Skill*: `queue-triage`") == 1
    assert "*Skill*: `check-workers`" in text
    assert len(text) <= M.MAX_SECTION


def test_root_cause_links_only_available_urls(monkeypatch):
    result = {"evidence": [
        {"kind": "log", "excerpt": "exact log excerpt", "source_url": "https://grafana.test/explore?orgId=1&x=y"},
        {"kind": "metric", "query": "up", "value": 1},
        {"kind": "deploy", "excerpt": "Release", "status": "unavailable"},
    ]}
    monkeypatch.setenv("WEB_APP_URL", "https://cinipal.test/")
    _, blocks = M.root_cause_message(result, investigation_id="inv")
    assert "<https://cinipal.test/investigations/inv|Open in Cinipal>" in blocks[0]["text"]["text"]
    evidence = next(block["text"]["text"] for block in blocks if block.get("block_id") == "cinipal_root_cause_evidence")
    assert "`exact log excerpt`  <https://grafana.test/explore?orgId=1&amp;x=y|Loki query>" in evidence
    assert evidence.count("|") == 1
    assert "Release (unavailable)" in evidence
    monkeypatch.delenv("WEB_APP_URL")
    _, blocks = M.root_cause_message(result, investigation_id="inv")
    assert "Open in Cinipal" not in str(blocks)


def test_root_cause_preserves_web_link_and_splits_citation_links_at_line_boundaries(monkeypatch):
    monkeypatch.setenv("WEB_APP_URL", "https://cinipal.test")
    source_url = "https://grafana.test/explore?panes=" + "x" * 1500
    result = {
        "root_cause": {"summary": "Long summary " * 300},
        "evidence": [{"kind": "log", "excerpt": "example log line", "source_url": source_url}] * 3,
    }
    _, blocks = M.root_cause_message(result, investigation_id="inv")
    assert "<https://cinipal.test/investigations/inv|Open in Cinipal>" in blocks[0]["text"]["text"]
    sections = [b["text"]["text"] for b in blocks if b.get("block_id", "").startswith("cinipal_root_cause_evidence")]
    assert len(sections) == 3
    assert all(f"<{source_url}|Loki query>" in section and len(section) <= M.MAX_SECTION for section in sections)


def test_fix_approval_card_shows_risk_duration_and_revert_details():
    _, blocks = M.fix_proposal_message({
        "action": "rebuild_price_cache", "target": "orders-sync", "reason": "Stale prices",
        "risk_level": "high", "duration": "2 minutes", "revertible": False,
        "revert_plan": "Restore the earlier snapshot", "expected_outcome": "Fresh prices",
    }, "prop-1")
    card = blocks[0]["text"]["text"]
    for line in (
        "*Risk level*: high", "*Duration*: 2 minutes", "*Revertible*: no", "*Why*: Stale prices",
        "*Revert plan*: Restore the earlier snapshot", "*Expected outcome*: Fresh prices",
    ):
        assert line in card


def test_fix_approval_card_shows_missing_values():
    _, blocks = M.fix_proposal_message({"action": "rebuild_price_cache"}, "prop-1")
    card = blocks[0]["text"]["text"]
    for label in ("Risk level", "Duration", "Revertible", "Why"):
        assert f"*{label}*: not given" in card


def test_fix_approval_card_shows_exact_change_buttons_and_optional_signin():
    fix = {"action": "restart_worker_pool", "params": {"pool": "orders-main"},
           "target": "orders-sync", "reason": "Workers are stalled"}
    _, blocks = M.fix_proposal_message(fix, "prop-1", signin_url="https://cinipal.example/sign-in")
    card = blocks[0]["text"]["text"]
    for field in ("restart_worker_pool", "pool", "orders-main", "orders-sync", "Workers are stalled"):
        assert field in card
    elements = next(block["elements"] for block in blocks if block["type"] == "actions")
    assert [(b["action_id"], b["text"]["text"], b["value"]) for b in elements] == [
        ("approve_fix", "Approve", "prop-1"), ("deny_fix", "Deny", "prop-1"),
    ]
    assert any(block.get("text", {}).get("text") == "<https://cinipal.example/sign-in|Sign in to approve>"
               for block in blocks)
    for kwargs in ({}, {"decision": "Rejected", "signin_url": "https://cinipal.example/sign-in"}):
        _, blocks = M.fix_proposal_message(fix, "prop-1", **kwargs)
        assert all(block.get("block_id") != "cinipal_fix_signin" for block in blocks)


def test_unknown_action_is_not_runnable():
    plan = M.fix_plan({"action": "drop_database"})
    assert not plan["runnable"]
    assert "not on the fix list" in plan["why_not"]


def test_none_action_is_not_runnable():
    plan = M.fix_plan({"action": "none"})
    assert not plan["runnable"] and plan["why_not"]


def test_action_without_param_is_runnable():
    plan = M.fix_plan({"action": "rebuild_price_cache", "params": {}})
    assert plan["runnable"] and plan["params"] == {}


def test_only_the_actions_own_param_is_kept():
    plan = M.fix_plan({"action": "restart_worker_pool", "params": {"pool": "orders-main", "extra": "x"}})
    assert plan["runnable"]
    assert plan["params"] == {"pool": "orders-main"}


def test_missing_or_bad_param_is_not_runnable():
    for params in ({}, {"pool": ""}, {"pool": "../../etc"}, {"pool": "a b"}, {"pool": 5}, "pool=x"):
        plan = M.fix_plan({"action": "restart_worker_pool", "params": params})
        assert not plan["runnable"], params


def test_redact_removes_token_shapes():
    out = M.redact("bot xoxb-1234-abcd app xapp-1-ABC model sk-ant-oat01-xyz")
    assert "xoxb-1234" not in out and "xapp-1-ABC" not in out and "sk-ant-oat01" not in out
    assert "[redacted]" in out


def test_redact_all_walks_nested_messages():
    msg = {"text": "xoxb-1-2", "blocks": [{"text": {"text": "xapp-1-2"}}], "n": 3}
    out = M.redact_all(msg)
    assert "xoxb" not in str(out) and "xapp" not in str(out)
    assert out["n"] == 3


def test_root_cause_message_renders_ruled_out_from_old_and_new_shapes():
    base = {
        "root_cause": {
            "summary": "Nightly price import reset the price cache.",
            "component": "price-cache",
            "trigger_component": "price-import",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "log",
                "query": '{service_name="orders-sync"}',
                "excerpt": "price-cache: cache reset by price-import",
                "ts": "2026-11-29T14:01:41.512Z",
            }
        ],
        "confidence": "high",
    }

    # Old shape: ruled_out with component + why only, no hypotheses key.
    old_shape = {
        **base,
        "ruled_out": [{"component": "payment-webhook", "why": "TLS errors started 2h earlier. Separate issue."}],
    }
    _, old_blocks = M.root_cause_message(old_shape)
    old_ruled = [b for b in old_blocks if b.get("block_id") == "cinipal_root_cause_ruled_out"]
    assert len(old_ruled) == 1
    assert "`payment-webhook`: TLS errors started 2h earlier." in old_ruled[0]["text"]["text"]
    assert "(evidence:" not in old_ruled[0]["text"]["text"]

    # New shape: ruled_out with evidence_refs alongside hypotheses.
    new_shape = {
        **base,
        "ruled_out": [
            {
                "component": "payment-webhook",
                "why": "TLS errors started 2h earlier. Separate issue.",
                "evidence_refs": ["ev-2"],
            }
        ],
        "hypotheses": [
            {
                "component": "price-cache",
                "statement": "Cache was reset by nightly import",
                "status": "confirmed",
                "reason": "Reset log precedes stale ratio jump",
                "evidence_refs": ["ev-1"],
            },
            {
                "component": "payment-webhook",
                "statement": "TLS errors caused stale prices",
                "status": "ruled_out",
                "reason": "TLS errors started 2h earlier.",
                "evidence_refs": ["ev-2"],
            },
        ],
    }
    _, new_blocks = M.root_cause_message(new_shape)
    new_ruled = [b for b in new_blocks if b.get("block_id") == "cinipal_root_cause_ruled_out"]
    assert len(new_ruled) == 1
    assert "`payment-webhook`: TLS errors started 2h earlier. (evidence: `ev-2`)" in new_ruled[0]["text"]["text"]

    # New hypotheses-only shape: ruled_out empty/omitted, falls back to ruled_out hypotheses.
    hyp_only = {**new_shape, "ruled_out": []}
    _, hyp_blocks = M.root_cause_message(hyp_only)
    hyp_ruled = [b for b in hyp_blocks if b.get("block_id") == "cinipal_root_cause_ruled_out"]
    assert len(hyp_ruled) == 1
    assert "`payment-webhook`: TLS errors started 2h earlier. (evidence: `ev-2`)" in hyp_ruled[0]["text"]["text"]
