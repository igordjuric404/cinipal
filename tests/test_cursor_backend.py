"""M13-07: Cursor CLI agent backend tests (permissions, stream normalization, repair, redaction)."""

from __future__ import annotations

import base64
import json
import os
import stat
import subprocess
from pathlib import Path

from app import agent, backends, messages

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures"
SCHEMA_INVESTIGATE = json.loads((REPO / "agent" / "schema-investigate.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ 1. Backend & model selection


def test_cursor_backend_model_selection():
    assert backends.normalize_backend("cursor") == "cursor"
    assert backends.resolve_model("cursor", None) == ("composer-1", False)
    assert backends.resolve_model("cursor", "composer-1") == ("composer-1", False)
    assert backends.resolve_model("cursor", "grok-code-fast-1") == ("grok-code-fast-1", False)
    assert "composer-1" in backends.CURSOR_MODELS
    assert "grok-code-fast-1" in backends.CURSOR_MODELS


def test_build_cursor_command_supports_resume_and_never_uses_force():
    inv = backends.build_cursor_command("investigate", requested_model="composer-1")
    assert inv[:5] == ["cursor-agent", "-p", "--output-format", "stream-json", "--model"]
    assert "composer-1" in inv
    assert "--workspace" in inv and "/kb" in inv
    assert "--force" not in inv
    assert "--resume" not in inv

    ver = backends.build_cursor_command(
        "verify", requested_model="grok-code-fast-1", session_id="cursor-chat-001"
    )
    assert "--resume" in ver
    assert "cursor-chat-001" in ver
    assert "--force" not in ver


# ------------------------------------------------------------------ 2. Read-only permission config & container


def test_cursor_permission_config_is_strictly_read_only():
    cfg = json.loads((REPO / "agent" / "cursor-cli-config.json").read_text(encoding="utf-8"))
    allow = set(cfg["permissions"]["allow"])
    deny = set(cfg["permissions"]["deny"])

    assert allow == {"Shell(cinipal-logs)", "Shell(cinipal-metrics)", "Shell(cinipal-knowledge)", "Read(/kb/**)"}
    for required_deny in ("Write(**)", "Edit(**)", "Delete(**)", "Shell(*)", "Read(/proc/**)", "Read(/state/**)"):
        assert required_deny in deny


def test_container_command_enforces_read_only_rootfs_and_no_extra_creds():
    cmd = agent.docker_command("C999", "investigate", "cinipal-agent-C999-investigate-1")
    assert "--read-only" in cmd
    assert "--tmpfs" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert f"{agent.KB_VOLUME}:/kb:ro" in cmd
    assert "/var/run/docker.sock" not in " ".join(cmd)

    env_names = [cmd[i + 1] for i, part in enumerate(cmd) if part == "-e"]
    assert "CURSOR_API_KEY" in env_names
    assert not any("SLACK" in e or "FIX" in e for e in env_names)


# ------------------------------------------------------------------ 3. Recorded stream normalization


def test_normalize_cursor_stream_from_recorded_fixture():
    lines = (FIXTURES / "cursor-stream-investigate.jsonl").read_text(encoding="utf-8").splitlines()
    res = backends.normalize_cursor_stream(
        lines,
        turn="investigate",
        schema=SCHEMA_INVESTIGATE,
        requested_model="composer-1",
    )
    assert res["type"] == "cinipal_result"
    assert res["ok"] is True
    assert res["backend"] == "cursor"
    assert res["model"] == "composer-1"
    assert res["session_id"] == "cursor-chat-001"
    assert res["usage"]["input_tokens"] == 1400
    assert res["usage"]["output_tokens"] == 280
    assert res["result"]["root_cause"]["component"] == "price-cache"
    assert res["result"]["fix"]["action"] == "rebuild_price_cache"
    assert len(res["status_lines"]) == 2


def test_normalize_cursor_stream_rejects_schema_violation():
    lines = (FIXTURES / "cursor-stream-invalid.jsonl").read_text(encoding="utf-8").splitlines()
    res = backends.normalize_cursor_stream(
        lines,
        turn="investigate",
        schema=SCHEMA_INVESTIGATE,
        requested_model="grok-code-fast-1",
    )
    assert res["ok"] is False
    assert res["backend"] == "cursor"
    assert res["session_id"] == "cursor-chat-bad"
    assert "required" in res["error"].lower() or "schema validation failed" in res["error"].lower()


# ------------------------------------------------------------------ 4. Schema repair path (entry script)


def test_entry_script_cursor_repairs_once_then_succeeds(tmp_path: Path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    counter_file = tmp_path / "calls.txt"
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    for f in (REPO / "agent").glob("prompt-*.md"):
        (app_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    for f in (REPO / "agent").glob("schema-*.json"):
        (app_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    # Copy cinipal-cursor-validate into fake_bin
    validator = fake_bin / "cinipal-cursor-validate"
    validator.write_text((REPO / "agent" / "bin" / "cinipal-cursor-validate").read_text(encoding="utf-8"), encoding="utf-8")
    validator.chmod(stat.S_IRWXU)

    # Fake cursor-agent: first call emits invalid stream, second call (with --resume) emits repaired stream.
    invalid_path = FIXTURES / "cursor-stream-invalid.jsonl"
    repair_path = FIXTURES / "cursor-stream-repair.jsonl"
    fake_cursor = fake_bin / "cursor-agent"
    fake_cursor.write_text(
        f"""#!/usr/bin/env bash
cat >/dev/null
echo "$@" >> "{counter_file}"
n="$(wc -l < "{counter_file}" | tr -d ' ')"
if [ "$n" = "1" ]; then
  cat "{invalid_path}"
else
  cat "{repair_path}"
fi
""",
        encoding="utf-8",
    )
    fake_cursor.chmod(stat.S_IRWXU)

    # Copy cinipal-agent pointing APP to tmp app_dir and /kb to tmp_path
    entry = tmp_path / "cinipal-agent"
    script_text = (REPO / "agent" / "bin" / "cinipal-agent").read_text(encoding="utf-8")
    script_text = script_text.replace("APP=/opt/cinipal", f"APP={app_dir}")
    script_text = script_text.replace("cd /kb", f"cd {tmp_path}")
    entry.write_text(script_text, encoding="utf-8")
    entry.chmod(stat.S_IRWXU)

    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ.get('PATH', '')}",
        "AGENT_BACKEND": "cursor",
        "AGENT_MODEL": "grok-code-fast-1",
        "CURSOR_API_KEY": "key_testcursor1234567890abcdef",
    }
    proc = subprocess.run(
        [str(entry), "investigate"],
        input=json.dumps({"alert": {"name": "OrdersSyncErrors"}}),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    calls = counter_file.read_text(encoding="utf-8").splitlines()
    assert len(calls) == 2
    assert "--resume cursor-chat-bad" in calls[1]
    last_line = json.loads(proc.stdout.strip().splitlines()[-1])
    assert last_line["type"] == "cinipal_result"
    assert last_line["ok"] is True
    assert last_line["backend"] == "cursor"
    assert last_line["model"] == "grok-code-fast-1"
    assert last_line["result"]["fix"]["action"] == "lower_sync_rate"


def test_entry_script_cursor_fails_after_one_failed_repair(tmp_path: Path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    counter_file = tmp_path / "calls.txt"
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    for f in (REPO / "agent").glob("prompt-*.md"):
        (app_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    for f in (REPO / "agent").glob("schema-*.json"):
        (app_dir / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")

    validator = fake_bin / "cinipal-cursor-validate"
    validator.write_text((REPO / "agent" / "bin" / "cinipal-cursor-validate").read_text(encoding="utf-8"), encoding="utf-8")
    validator.chmod(stat.S_IRWXU)

    invalid_path = FIXTURES / "cursor-stream-invalid.jsonl"
    fake_cursor = fake_bin / "cursor-agent"
    fake_cursor.write_text(
        f"""#!/usr/bin/env bash
cat >/dev/null
echo "$@" >> "{counter_file}"
cat "{invalid_path}"
""",
        encoding="utf-8",
    )
    fake_cursor.chmod(stat.S_IRWXU)

    entry = tmp_path / "cinipal-agent"
    script_text = (REPO / "agent" / "bin" / "cinipal-agent").read_text(encoding="utf-8")
    script_text = script_text.replace("APP=/opt/cinipal", f"APP={app_dir}")
    script_text = script_text.replace("cd /kb", f"cd {tmp_path}")
    entry.write_text(script_text, encoding="utf-8")
    entry.chmod(stat.S_IRWXU)

    env = {
        **os.environ,
        "PATH": f"{fake_bin}:{os.environ.get('PATH', '')}",
        "AGENT_BACKEND": "cursor",
        "AGENT_MODEL": "grok-code-fast-1",
        "CURSOR_API_KEY": "key_testcursor1234567890abcdef",
    }
    proc = subprocess.run(
        [str(entry), "investigate"],
        input=json.dumps({"alert": {"name": "OrdersSyncErrors"}}),
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 1
    assert len(counter_file.read_text(encoding="utf-8").splitlines()) == 2
    last_line = json.loads(proc.stdout.strip().splitlines()[-1])
    assert last_line["type"] == "cinipal_result"
    assert last_line["ok"] is False
    assert "schema validation failed" in last_line["error"]


# ------------------------------------------------------------------ 5. Redaction & .env.example


def test_cursor_api_key_is_redacted(monkeypatch):
    secret = "key_0123456789abcdefABCDEF987654"
    monkeypatch.setenv("CURSOR_API_KEY", secret)
    b64 = base64.b64encode(secret.encode()).decode()
    out = messages.redact(f"auth failed: {secret} / {b64} / {secret[::-1]} / crsr_abcdefghijklmnop1234")
    assert secret not in out
    assert b64 not in out
    assert secret[::-1] not in out
    assert "crsr_abcdefghijklmnop1234" not in out


def test_env_example_documents_cursor_models():
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    assert "CURSOR_API_KEY=" in text
    assert "composer-1" in text
    assert "grok-code-fast-1" in text
