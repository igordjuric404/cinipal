"""Start one agent turn with `docker run` (spec 4.4) and read its output."""

import json
import os
import subprocess
import threading
from collections import deque
from typing import Callable

from .backends import DailyTurnCounter, normalize_backend
from .injection import wrap_turn_input
from .messages import redact

IMAGE = os.environ.get("AGENT_IMAGE", "cinipal-agent:latest")
NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
TIMEOUT = int(os.environ.get("CALL_TIMEOUT_MODEL_S") or os.environ.get("AGENT_TURN_TIMEOUT") or "300")
KB_VOLUME = "cinipal-kb"  # the exact Docker volume name (connector/compose.yml)

# Spec 4.3.1: the URLs to use when a key is empty (see demo/README.md).
URL_DEFAULTS = {
    "LOKI_URL": "http://lgtm:3100",
    "PROM_URL": "http://lgtm:9090",
    "GRAFANA_URL": "http://lgtm:3000",
}


def container_name(incident_id: str, turn: str, n: int) -> str:
    """`cinipal-agent-<channel id>-<turn>-<n>`: one name per turn run, so two runs never clash."""
    return f"cinipal-agent-{incident_id}-{turn}-{n}"


def state_volume(incident_id: str) -> str:
    return f"cinipal-agent-state-{incident_id}"


def remove_volume_agents(volume: str) -> None:
    """Remove agent containers that still use `volume`. A connector that died leaves its last one running."""
    try:
        found = subprocess.run(
            ["docker", "ps", "-aq", "--filter", f"volume={volume}", "--filter", "name=^cinipal-agent-"],
            capture_output=True, text=True,
        )
        ids = (found.stdout or "").split()
        if ids:
            subprocess.run(["docker", "rm", "-f", *ids], capture_output=True)
    except OSError as e:
        print(f"could not look for left-over agents: {e}", flush=True)


def docker_command(
    incident_id: str,
    turn: str,
    name: str,
    volume: str | None = None,
    *,
    role: str | None = None,
) -> list[str]:
    cmd = [
        "docker", "run", "--rm", "-i",
        "--name", name,
        "--network", NETWORK,
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "CURSOR_API_KEY", "-e", "AGENT_BACKEND", "-e", "AGENT_MODEL", "-e", "AGENT_MODE",
        "-e", "LOKI_URL", "-e", "PROM_URL", "-e", "GRAFANA_URL",
        "-e", "CALL_TIMEOUT_TOOL_S", "-e", "CALL_RETRIES_TOOL",
    ]
    if role:
        cmd.extend(["-e", "AGENT_ROLE"])
    cmd.extend([
        "-v", f"{volume or state_volume(incident_id)}:/state",
        # Feature B: the knowledge base volume, read-only for every turn (only a click writes to it).
        "-v", f"{KB_VOLUME}:/kb:ro",
        IMAGE, turn,
    ])
    return cmd


def run_turn(incident_id: str, turn: str, input_obj: dict, on_line: Callable[[dict], None],
             name: str, timeout: int | float = TIMEOUT,
             turn_counter: DailyTurnCounter | None = None,
             volume: str | None = None,
             role: str | None = None) -> dict:
    """Run one turn in the container `name`. Calls on_line(obj) for each JSON line of stdout.
    Returns the last `cinipal_result` object, or {"ok": False, "error": ...}."""
    env = dict(os.environ)
    if role:
        env["AGENT_ROLE"] = role
    # An empty value counts as not set.
    for k, v in {**URL_DEFAULTS, "AGENT_BACKEND": "claude", "AGENT_MODEL": "sonnet", "AGENT_MODE": "real"}.items():
        if not env.get(k):
            env[k] = v

    if env.get("AGENT_MODE") != "replay":
        try:
            backend = normalize_backend(env.get("AGENT_BACKEND"))
        except ValueError as e:
            return {"type": "cinipal_result", "ok": False, "error": str(e)}
        if backend == "codex":
            counter = turn_counter or DailyTurnCounter()
            allowed, refusal = counter.check_and_increment(backend)
            if not allowed:
                return {"type": "cinipal_result", "ok": False, "backend": backend, "error": refusal}
    # A left-over container with this name (from before a connector restart) would block the run.
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)

    try:
        proc = subprocess.Popen(
            docker_command(incident_id, turn, name, volume, role=role), env=env, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=1,
        )
    except OSError as e:
        return {"type": "cinipal_result", "ok": False, "error": f"could not start docker: {e}"}

    timed_out = threading.Event()

    def kill():
        timed_out.set()
        subprocess.run(["docker", "kill", name], capture_output=True)
        proc.kill()

    timer = threading.Timer(timeout, kill)
    timer.start()

    stderr_tail: deque = deque(maxlen=20)
    err_thread = threading.Thread(target=lambda: [stderr_tail.append(l) for l in proc.stderr], daemon=True)
    err_thread.start()

    result = None
    try:
        proc.stdin.write(json.dumps(wrap_turn_input(input_obj)) + "\n")
        proc.stdin.close()
        for raw in proc.stdout:
            raw = raw.strip()
            if not raw.startswith("{"):
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            if obj.get("type") == "cinipal_result":
                result = obj
            try:
                on_line(obj)
            except Exception as e:  # progress is best effort
                print(f"progress callback failed: {redact(e)}", flush=True)
        proc.wait()
    except (BrokenPipeError, OSError) as e:
        proc.kill()
        return {"type": "cinipal_result", "ok": False, "error": f"agent pipe error: {e}"}
    finally:
        timer.cancel()
        err_thread.join(timeout=2)

    if timed_out.is_set():
        return {"type": "cinipal_result", "ok": False, "timed_out": True,
                "error": f"the agent turn took longer than {timeout} seconds"}
    if result is None:
        tail = redact("".join(stderr_tail))[-800:]
        return {"type": "cinipal_result", "ok": False,
                "error": f"no cinipal_result line (exit code {proc.returncode}). stderr: {tail}"}
    return result
