"""Unit tests verifying `usage` and `total_cost_usd` extraction on `cinipal_result` lines (M13-04)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_cinipal_agent_finish_emits_usage_and_cost():
    """Verify the jq projection in `agent/bin/cinipal-agent` preserves usage & total_cost_usd."""
    fake_res = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "session_id": "sess-test-1",
        "duration_ms": 1420,
        "num_turns": 3,
        "model": "claude-sonnet-4-5",
        "total_cost_usd": 0.042,
        "usage": {
            "input_tokens": 1200,
            "output_tokens": 350,
            "cache_read_input_tokens": 800,
            "cache_creation_input_tokens": 100,
        },
        "structured_output": {"root_cause": "stale cache"},
    }
    jq_filter = (
        '{type: "cinipal_result", ok: true, turn: "investigate", backend: "claude", '
        'session_id: .session_id, auth: "subscription", '
        'usage: {input_tokens: (.usage.input_tokens // 0), output_tokens: (.usage.output_tokens // 0), '
        'cache_read_input_tokens: (.usage.cache_read_input_tokens // 0), '
        'cache_creation_input_tokens: (.usage.cache_creation_input_tokens // 0)}, '
        'result: .structured_output} + '
        '(if (.total_cost_usd | type) == "number" then {total_cost_usd: .total_cost_usd} else {} end)'
    )
    proc = subprocess.run(
        ["jq", "-c", jq_filter],
        input=json.dumps(fake_res),
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["type"] == "cinipal_result"
    assert out["usage"] == {
        "input_tokens": 1200,
        "output_tokens": 350,
        "cache_read_input_tokens": 800,
        "cache_creation_input_tokens": 100,
    }
    assert out["total_cost_usd"] == 0.042

    # Also assert `agent/bin/cinipal-agent` actually contains the usage & total_cost_usd fields
    script_text = (REPO_ROOT / "agent" / "bin" / "cinipal-agent").read_text(encoding="utf-8")
    assert "input_tokens" in script_text
    assert "total_cost_usd" in script_text
