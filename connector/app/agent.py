"""Start one agent turn with `docker run` (spec 4.4) and read its output."""

import contextlib
import contextvars
import json
import os
import subprocess
import threading
from collections import deque
from typing import Callable, Collection

from .backends import DailyTurnCounter, normalize_backend
from .injection import wrap_turn_input
from .kb import knowledge_search_token
from .messages import redact
from tools.tokens import mint_turn_token

IMAGE = os.environ.get("AGENT_IMAGE", "cinipal-agent:latest")
NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_agents")
TIMEOUT = int(os.environ.get("CALL_TIMEOUT_MODEL_S") or os.environ.get("AGENT_TURN_TIMEOUT") or "300")
CODEX_VERIFICATION_TURNS = frozenset({"verify", "verify-findings"})
KB_VOLUME = "cinipal-kb"  # the exact Docker volume name (connector/compose.yml)

# M02-05: Agents reach connectors only through the MCP tool server boundary.
TOOLS_URL_DEFAULT = "http://tools:8075"

_turn_binding: contextvars.ContextVar[tuple[str | None, str | None, str | None]] = contextvars.ContextVar(
    "cinipal_agent_turn_binding",
    default=(None, None, None),
)


@contextlib.contextmanager
def turn_context(org_id: str | None, investigation_id: str | None, turn_id: str):
    """Bind the active turn for token creation and audit events."""
    tok = _turn_binding.set((org_id, investigation_id, turn_id))
    try:
        yield
    finally:
        _turn_binding.reset(tok)


def current_turn_id() -> str | None:
    return _turn_binding.get()[2]


_blocked_reads_provider: Callable[[str, str | None], list[str]] | None = None


def set_blocked_reads_provider(provider: Callable[[str, str | None], list[str]] | None) -> None:
    """`provider(incident_id, investigation_id)` names the read tools an admin blocked."""
    global _blocked_reads_provider
    _blocked_reads_provider = provider


def container_name(incident_id: str, turn: str, n: int) -> str:
    """`cinipal-agent-<channel id>-<turn>-<n>`: one name per turn run, so two runs never clash."""
    return f"cinipal-agent-{incident_id}-{turn}-{n}"


def state_volume(incident_id: str) -> str:
    return f"cinipal-agent-state-{incident_id}"


def remove_volume_agents(volume: str) -> None:
    """Remove agent containers that still use `volume`. A connector that died leaves its last one running."""
    try:
        found = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.Names}}",
             "--filter", f"volume={volume}", "--filter", "name=^cinipal-agent-"],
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


def remove_expired_volume(volume: str) -> bool | None:
    """Remove an unused volume. None means absent and False means retry later."""
    try:
        result = subprocess.run(["docker", "volume", "rm", volume], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode == 0:
        return True
    return None if "no such volume" in result.stderr.lower() else False


def docker_command(
    incident_id: str,
    turn: str,
    name: str,
    volume: str | None = None,
    *,
    role: str | None = None,
    blocked_reads: Collection[str] = (),
    codex: bool = False,
) -> list[str]:
    cmd = [
        "docker", "run", "--rm", "-i", "--log-driver=none",
        "--name", name,
        "--network", NETWORK,
        "--cpus", "2",
        "--memory", "2g",
        "--memory-swap", "2g",
        "--pids-limit", "256",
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
    if codex:
        cmd.extend(["-e", "CODEX_API_KEY"])
    if blocked_reads:
        cmd.extend(["-e", "CINIPAL_BLOCKED_READS"])
    # Feature B: the knowledge base volume, read-only for every turn (only a click writes to it).
    kb_mount = ["-v", f"{KB_VOLUME}:/kb:ro"]
    if "kb-read" in blocked_reads:
        # An empty folder. cinipal-knowledge then needs its token from the environment.
        kb_mount = ["--tmpfs", "/kb:ro,size=1m", "-e", "KNOWLEDGE_SEARCH_TOKEN"]
    cmd.extend(["-v", f"{volume or state_volume(incident_id)}:/state", *kb_mount, IMAGE, turn])
    return cmd


def isolate_provider_environment(env: dict[str, str], backend: str | None) -> None:
    for provider, key in {"claude": "CLAUDE_CODE_OAUTH_TOKEN", "cursor": "CURSOR_API_KEY", "codex": "CODEX_API_KEY"}.items():
        if provider != backend:
            env.pop(key, None)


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
    ctx_org, ctx_inv, active_turn_id = _turn_binding.get()
    effective_org = org_id or ctx_org
    effective_inv = investigation_id or ctx_inv
    if effective_org and effective_inv:
        env["CINIPAL_TOOLS_TOKEN"] = mint_turn_token(
            effective_org,
            effective_inv,
            turn=turn,
            turn_id=active_turn_id,
            ttl_s=max(int(timeout) + 60, 120),
        )
    elif not env.get("CINIPAL_TOOLS_TOKEN"):
        env["CINIPAL_TOOLS_TOKEN"] = ""

    blocked_reads: list[str] = []
    if _blocked_reads_provider is not None:
        try:
            blocked_reads = _blocked_reads_provider(incident_id, effective_inv)
        except Exception as e:  # never start a turn with a tool an admin may have blocked
            return {"type": "cinipal_result", "ok": False, "error": f"could not read tool permissions: {redact(e)}"}
    env["CINIPAL_BLOCKED_READS"] = ",".join(blocked_reads)
    if "kb-read" in blocked_reads:
        env["KNOWLEDGE_SEARCH_TOKEN"] = knowledge_search_token()

    backend = None
    if env.get("AGENT_MODE") != "replay":
        if turn in CODEX_VERIFICATION_TURNS and env.get("CINIPAL_VERIFY_BACKEND", "").strip():
            env["AGENT_BACKEND"] = env["CINIPAL_VERIFY_BACKEND"].strip()
        try:
            backend = normalize_backend(env.get("AGENT_BACKEND"))
        except ValueError as e:
            return {"type": "cinipal_result", "ok": False, "error": str(e)}
        if backend == "codex":
            if turn not in CODEX_VERIFICATION_TURNS or not env.get("CODEX_API_KEY", "").strip():
                return {"type": "cinipal_result", "ok": False, "backend": backend,
                        "error": "Codex requires a verification turn and a configured verification API key."}
            counter = turn_counter or DailyTurnCounter(
                database_url=os.environ.get("CINIPAL_RUNTIME_DATABASE_URL"), org_id=effective_org,
            )
            allowed, refusal = counter.check_and_increment(backend)
            if not allowed:
                return {"type": "cinipal_result", "ok": False, "backend": backend, "error": refusal}
    isolate_provider_environment(env, backend)
    # A left-over container with this name (from before a connector restart) would block the run.
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)

    try:
        proc = subprocess.Popen(
            docker_command(incident_id, turn, name, volume, role=role, blocked_reads=blocked_reads, codex=backend == "codex"),
            env=env, text=True,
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
    helper_calls = []

    def read_stderr():
        for raw in proc.stderr:
            if raw.startswith('{"type":"cinipal_helper_call",'):
                try:
                    helper_calls.append(json.loads(raw))
                except json.JSONDecodeError:
                    pass
            else:
                stderr_tail.append(raw)

    err_thread = threading.Thread(target=read_stderr, daemon=True)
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
        for call in helper_calls:
            try:
                on_line(call)
            except Exception as e:
                print(f"helper trail callback failed: {redact(e)}", flush=True)

    if timed_out.is_set():
        return {"type": "cinipal_result", "ok": False, "timed_out": True,
                "error": f"the agent turn took longer than {timeout} seconds"}
    if result is None:
        tail = redact("".join(stderr_tail))[-800:]
        return {"type": "cinipal_result", "ok": False,
                "error": f"no cinipal_result line (exit code {proc.returncode}). stderr: {tail}"}
    return result
