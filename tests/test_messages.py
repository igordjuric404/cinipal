"""connector/app/messages.py: the fix allowlist and token redaction."""
from app import messages as M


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
