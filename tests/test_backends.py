"""Unit tests for M13-08 pluggable agent backends and Codex verification-only enforcement."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))
sys.path.insert(0, str(ROOT / "scripts"))

from app.agent import docker_command, run_turn  # noqa: E402
from app.backends import (  # noqa: E402
    BACKENDS,
    CODEX_DAILY_TURN_CAP,
    CODEX_MODEL,
    DailyTurnCounter,
    assert_eval_allowed,
    build_codex_command,
    normalize_backend,
    normalize_codex_stream,
    resolve_model,
)
from app.messages import redact  # noqa: E402
from check_backend_guard import check_target  # noqa: E402


def test_backend_table_and_model_pinning() -> None:
    assert BACKENDS["codex"]["verify_only"] is True
    assert BACKENDS["codex"]["daily_turn_cap"] == 30
    assert BACKENDS["claude"]["verify_only"] is False
    assert BACKENDS["cursor"]["verify_only"] is False

    assert normalize_backend("CODEX") == "codex"
    with pytest.raises(ValueError):
        normalize_backend("unknown-backend")

    # Codex ALWAYS pins gpt-6-luna regardless of AGENT_MODEL override.
    model, ignored = resolve_model("codex", "gpt-6.2-sol")
    assert model == CODEX_MODEL == "gpt-6-luna"
    assert ignored is True

    cmd = build_codex_command("investigate", requested_model="gpt-6.2-sol")
    assert cmd[:4] == ["codex", "exec", "-m", "gpt-6-luna"]
    assert "-s" in cmd and cmd[cmd.index("-s") + 1] == "read-only"
    assert "--output-schema" in cmd

    # Entry script pins CODEX_MODEL="gpt-6-luna"
    entry = (ROOT / "agent/bin/cinipal-agent").read_text(encoding="utf-8")
    assert 'CODEX_MODEL="gpt-6-luna"' in entry
    assert "AGENT_BACKEND" in docker_command("C1", "investigate", "name")


def test_assert_eval_allowed_blocks_codex_with_no_override(monkeypatch: pytest.MonkeyPatch) -> None:
    # Even if someone sets arbitrary override env vars, Codex is still refused with exit code 3.
    monkeypatch.setenv("ALLOW_CODEX_EVAL", "1")
    monkeypatch.setenv("FORCE", "1")
    with pytest.raises(SystemExit) as exc:
        assert_eval_allowed("codex")
    assert exc.value.code == 3

    # Claude and Cursor are allowed.
    assert_eval_allowed("claude")
    assert_eval_allowed("cursor")


def test_make_guard_refuses_gate_and_agent_scenarios_on_codex() -> None:
    with pytest.raises(SystemExit) as exc1:
        check_target("gate", backend="codex")
    assert exc1.value.code == 3

    with pytest.raises(SystemExit) as exc2:
        check_target("e2e-scenarios", backend="codex", phase="agent")
    assert exc2.value.code == 3

    with pytest.raises(SystemExit) as exc3:
        check_target("e2e-scenarios", backend="codex", phase="all")
    assert exc3.value.code == 3

    # Demo phase (no agent) and non-codex backends pass.
    assert check_target("e2e-scenarios", backend="codex", phase="demo") == 0
    assert check_target("gate", backend="claude") == 0
    assert check_target("e2e-scenarios", backend="cursor", phase="agent") == 0


def test_codex_daily_turn_cap_with_fake_clock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    now = [dt.datetime(2026, 12, 25, 10, 0, tzinfo=dt.timezone.utc)]
    counter = DailyTurnCounter(tmp_path / "backend-usage.json", clock=lambda: now[0])

    for i in range(CODEX_DAILY_TURN_CAP):
        ok, msg = counter.check_and_increment("codex")
        assert ok, f"Turn {i + 1} should be allowed: {msg}"

    # 31st turn of the same UTC day is refused both directly and via run_turn().
    ok, msg = counter.check_and_increment("codex")
    assert not ok
    assert "30/30" in msg

    monkeypatch.setenv("AGENT_BACKEND", "codex")
    monkeypatch.setenv("AGENT_MODE", "real")
    monkeypatch.setenv("CODEX_API_KEY", "test-verification-credential")
    res = run_turn("C123", "verify", {"channel": "C123"}, lambda _: None, "n1", turn_counter=counter)
    assert res["ok"] is False
    assert "30/30" in res["error"]

    # Next UTC day resets cleanly.
    now[0] = dt.datetime(2026, 12, 26, 0, 1, tzinfo=dt.timezone.utc)
    ok_next, _ = counter.check_and_increment("codex")
    assert ok_next


def test_normalize_codex_stream_and_redaction() -> None:
    lines = [
        json.dumps({"type": "thread.started", "thread_id": "thr-abc-123"}),
        json.dumps(
            {
                "type": "turn.completed",
                "usage": {"input_tokens": 12000, "output_tokens": 450, "cached_input_tokens": 8000},
            }
        ),
    ]
    res = normalize_codex_stream(lines, turn="investigate", structured_output={"root_cause": "pool full"})
    assert res["type"] == "cinipal_result"
    assert res["ok"] is True
    assert res["backend"] == "codex"
    assert res["model"] == "gpt-6-luna"
    assert res["session_id"] == "thr-abc-123"
    assert res["usage"]["input_tokens"] == 12000
    assert res["usage"]["cache_read_input_tokens"] == 8000

    # Codex/OpenAI token formats are redacted.
    sample_jwt = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ1c2VyLTEyMzQ1Njc4OTAifQ.sig1234567890abcdef12345"
    sample_key = "sk-proj-abcDEF1234567890xyz"
    cleaned = redact(f"auth failed: {sample_jwt} and {sample_key}")
    assert sample_jwt not in cleaned
    assert sample_key not in cleaned
    assert cleaned.count("[redacted]") == 2
