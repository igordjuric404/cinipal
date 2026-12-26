"""Start one agent turn with `docker run` (spec 4.4) and read its output."""

import contextlib
import contextvars
import json
import os
import subprocess
import threading
from collections import deque
from typing import Callable

from .backends import DailyTurnCounter, normalize_backend
from .injection import wrap_turn_input
from .messages import redact
from tools.tokens import mint_turn_token

IMAGE = os.environ.get("AGENT_IMAGE", "cinipal-agent:latest")
NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
TIMEOUT = int(os.environ.get("CALL_TIMEOUT_MODEL_S") or os.environ.get("AGENT_TURN_TIMEOUT") or "300")
KB_VOLUME = "cinipal-kb"  # the exact Docker volume name (connector/compose.yml)

# M02-05: Agents reach connectors only through the MCP tool server boundary.
TOOLS_URL_DEFAULT = "http://tools:8075"

_turn_binding: contextvars.ContextVar[tuple[str | None, str | None]] = contextvars.ContextVar(
    "cinipal_agent_turn_binding",
    default=(None, None),
)


@contextlib.contextmanager
def turn_context(org_id: str | None, investigation_id: str | None):
    """Bind (org_id, investigation_id) for the active run_turn call on this thread."""
    tok = _turn_binding.set((org_id, investigation_id))
    try:
        yield
    finally:
        _turn_binding.reset(tok)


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


def remove_state_volume(volume: str) -> bool:
    """Remove an agent volume. False when there is none, or a container still uses it."""
    try:
        if subprocess.run(["docker", "volume", "inspect", volume], capture_output=True).returncode:
            return False
        removed = subprocess.run(["docker", "volume", "rm", volume], capture_output=True, text=True)
    except OSError as e:
        print(f"could not remove volume {volume}: {e}", flush=True)
        return False
    if removed.returncode:
        print(f"could not remove volume {volume}: {removed.stderr.strip()}", flush=True)
    return removed.returncode == 0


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
        "-e", "CINIPAL_TOOLS_URL", "-e", "CINIPAL_TOOLS_TOKEN",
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
             role: str | None = None,
             org_id: str | None = None,
             investigation_id: str | None = None) -> dict:
    """Run one turn in the container `name`. Calls on_line(obj) for each JSON line of stdout.
    Returns the last `cinipal_result` object, or {"ok": False, "error": ...}."""
    env = dict(os.environ)
    if role:
        env["AGENT_ROLE"] = role
    # An empty value counts as not set.
    defaults = {
        "CINIPAL_TOOLS_URL": TOOLS_URL_DEFAULT,
        "AGENT_BACKEND": "claude",
        "AGENT_MODEL": "sonnet",
        "AGENT_MODE": "real",
    }
    for k, v in defaults.items():
        if not env.get(k):
            env[k] = v
    ctx_org, ctx_inv = _turn_binding.get()
    effective_org = org_id or ctx_org
    effective_inv = investigation_id or ctx_inv
    if effective_org and effective_inv:
        env["CINIPAL_TOOLS_TOKEN"] = mint_turn_token(
            effective_org,
            effective_inv,
            turn=turn,
            ttl_s=max(int(timeout) + 60, 120),
        )
    elif not env.get("CINIPAL_TOOLS_TOKEN"):
        env["CINIPAL_TOOLS_TOKEN"] = ""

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
