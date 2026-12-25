"""The repo hook .claude/hooks/no_codex_benchmark.py blocks benchmarks and eval runs on the Codex backend
(owner rule, 2026-12-15), forces the Luna model on every Codex run, and lets single verification runs through."""
import importlib.util
import json
import subprocess
import sys

import pytest
from conftest import ROOT

HOOK = ROOT / ".claude" / "hooks" / "no_codex_benchmark.py"
if not HOOK.exists():
    pytest.skip("Local Codex guard hook is not installed", allow_module_level=True)

SPEC = importlib.util.spec_from_file_location("hook", HOOK)
hook = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hook)


@pytest.mark.parametrize("cmd", [
    "AGENT_BACKEND=codex make eval",
    "AGENT_BACKEND=codex make e2e-scenarios PHASE=agent",
    "AGENT_BACKEND=codex make gate",
    "codex exec 'run the benchmark'",
    "for i in $(seq 1 20); do codex exec -m gpt-6-luna --json 'x'; done",
    "codex exec 'Return ok'",
    "codex exec -m gpt-6.2-sol 'Return ok'",
    "codex exec --model gpt-6.1-terra 'x'",
    "codex exec -m gpt-6-luna -c model=gpt-6.2-sol 'x'",
    "AGENT_BACKEND=codex AGENT_MODEL=gpt-6.2-sol make e2e-agent",
    "AGENT_BACKEND=codex python scripts/run_eval.py --subset hard",
])
def test_blocks_codex_benchmarks(cmd, tmp_path):
    assert hook.verdict(cmd, tmp_path)


@pytest.mark.parametrize("cmd", [
    "AGENT_BACKEND=codex make e2e-agent",
    "codex exec --ephemeral -s read-only -m gpt-6-luna 'Return ok'",
    "codex login status",
    "codex --version",
    "AGENT_BACKEND=cursor make eval SUBSET=hard",
    "make test",
    "make e2e-scenarios-hermetic",
])
def test_allows_verification_and_other_backends(cmd, tmp_path):
    assert hook.verdict(cmd, tmp_path) is None


def test_env_file_backend_counts(tmp_path):
    (tmp_path / ".env").write_text("AGENT_BACKEND=codex\n")
    assert hook.verdict("make eval SUBSET=hard", tmp_path)
    assert hook.verdict("make e2e-scenarios PHASE=agent", tmp_path)  # model-calling suite blocked when .env says codex
    assert hook.verdict("make e2e-scenarios-hermetic", tmp_path) is None  # no model calls
    assert hook.verdict("make e2e-agent", tmp_path) is None


def test_exit_code_two_blocks(tmp_path):
    payload = json.dumps({"tool_input": {"command": "AGENT_BACKEND=codex make eval"}, "cwd": str(tmp_path)})
    r = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True)
    assert r.returncode == 2 and "Codex" in r.stderr
