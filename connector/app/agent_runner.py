"""Unix-socket worker for the connector's tightly scoped agent container operations."""

import json
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
from pathlib import Path

from .agent import docker_command, isolate_provider_environment
from .backends import normalize_backend

RUNTIME_SOCKET = "/run/cinipal-runner/agent.sock"
ENGINE = "/usr/local/libexec/cinipal-docker"
AGENT = re.compile(r"cinipal-agent-[a-zA-Z0-9][a-zA-Z0-9_.-]{0,110}\Z")
VOLUME = re.compile(r"cinipal-agent-state-[a-zA-Z0-9][a-zA-Z0-9_.-]{0,120}\Z")
TURNS = frozenset({
    "investigate", "verify", "verify-findings", "ask", "runbook", "postmortem", "postmortem_edit",
    "triage", "review", "test", "verifier", "communicator",
})
OWNER_LABEL = "cinipal.agent.runner=managed"
SWEEP = "find /state/claude -mindepth 1 ! -name 'session_id' -exec rm -rf {} + 2>/dev/null || true"
MAX_REQUEST = 4 * 1024 * 1024


def allowed_command(args):
    """Validate an argv against commands the application generates and reconstruct run commands."""
    if not isinstance(args, list) or not args or any(not isinstance(arg, str) for arg in args):
        raise ValueError("Invalid agent runner command.")
    if args[:2] == ["rm", "-f"] and len(args) > 2 and all(
        AGENT.fullmatch(name) for name in args[2:]
    ):
        return args[:2], args[2:]
    if args[0] == "kill" and len(args) == 2 and AGENT.fullmatch(args[1]):
        return ["kill"], args[1:]
    if args[:2] in (["volume", "inspect"], ["volume", "rm"]) and len(args) == 3 and VOLUME.fullmatch(args[2]):
        return args, []
    if args == ["ps", "-a", "--format", "{{.Names}}"]:
        return ["ps", "-a", "--filter", f"label={OWNER_LABEL}", "--format", "{{.Names}}"], []
    if (
        args[:4] == ["ps", "-a", "--format", "{{.Names}}"] and len(args) == 8
        and args[4] == "--filter" and args[5].startswith("volume=") and VOLUME.fullmatch(args[5][7:])
        and args[6:] == ["--filter", "name=^cinipal-agent-"]
    ):
        return args + ["--filter", f"label={OWNER_LABEL}"], []
    if len(args) == 8 and args[:3] == ["run", "--rm", "-v"]:
        volume, _, mount = args[3].partition(":")
        if VOLUME.fullmatch(volume) and mount == "/state" and args[4:] == ["busybox", "sh", "-c", SWEEP]:
            return ["run", "--rm", "--network=none", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                    "--read-only", "--memory=64m", "--pids-limit=16", "-v", args[3], *args[4:]], []
    if args[:1] == ["run"] and len(args) > 12 and args[-1] in TURNS:
        name = args[args.index("--name") + 1] if "--name" in args[:-1] else ""
        mounts = [value for flag, value in zip(args, args[1:]) if flag == "-v" and value.endswith(":/state")]
        volume = mounts[0].removesuffix(":/state") if len(mounts) == 1 else ""
        if AGENT.fullmatch(name) and VOLUME.fullmatch(volume):
            canonical = docker_command(
                "", args[-1], name, volume,
                role="AGENT_ROLE" if "AGENT_ROLE" in args else None,
                blocked_reads=("kb-read",) if "/kb:ro,size=1m" in args else
                              (("blocked",) if "CINIPAL_BLOCKED_READS" in args else ()),
                codex="CODEX_API_KEY" in args and args[-1] in ("verify", "verify-findings"),
            )[1:]
            if args == canonical:
                return [*args[:1], "--label", OWNER_LABEL, *args[1:]], []
    raise ValueError("Agent runner rejected the requested operation.")


class RequestHandler(socketserver.StreamRequestHandler):
    def send(self, **frame):
        self.wfile.write((json.dumps(frame) + "\n").encode())

    def handle(self):
        self.request.settimeout(30)
        try:
            raw = self.rfile.readline(MAX_REQUEST + 1)
            if len(raw) > MAX_REQUEST:
                raise ValueError("Agent runner request is too large.")
            request = json.loads(raw)
            args, managed_names = allowed_command(request["args"])
            env_keys = {value for flag, value in zip(args, args[1:]) if flag == "-e"}
            env = dict(os.environ)
            isolate_provider_environment(env, None)
            env.update({k: v for k, v in request.get("env", {}).items() if k in env_keys and isinstance(v, str)})
            if args[0] == "run" and "AGENT_BACKEND" in env_keys:
                backend = None if env.get("AGENT_MODE") == "replay" else normalize_backend(env.get("AGENT_BACKEND"))
                isolate_provider_environment(env, backend)
            if managed_names:
                selected = subprocess.run(
                    [ENGINE, "inspect", "--format", '{{index .Config.Labels "cinipal.agent.runner"}}', *managed_names],
                    capture_output=True, text=True, timeout=15,
                )
                if selected.returncode or selected.stdout.splitlines() != ["managed"] * len(managed_names):
                    self.send(exit=1)
                    return
                args.extend(managed_names)
            proc = subprocess.Popen(
                [ENGINE, *args], env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
            )
            timer = threading.Timer(1800, proc.kill)
            timer.daemon = True
            timer.start()

            def copy(stream, key):
                try:
                    for line in stream:
                        with lock:
                            self.send(**{key: line})
                except OSError:
                    proc.kill()

            lock = threading.Lock()
            stderr = threading.Thread(target=copy, args=(proc.stderr, "stderr"), daemon=True)
            stderr.start()
            try:
                with proc.stdin:
                    proc.stdin.write(request.get("input", "") if "-i" in args else "")
                copy(proc.stdout, "stdout")
                code = proc.wait()
                stderr.join()
                self.send(exit=code)
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
            try:
                self.send(stderr="Agent runner could not complete the operation.\n", exit=1)
            except OSError:
                pass


class RunnerServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def run_server(path):
    target = Path(path)
    target.unlink(missing_ok=True)
    with RunnerServer(str(target), RequestHandler) as server:
        target.chmod(0o600)
        server.serve_forever()


def run_client(path, args):
    request = {
        "args": args,
        "env": {key: os.environ[key] for flag, key in zip(args, args[1:]) if flag == "-e" and key in os.environ},
        "input": sys.stdin.readline(MAX_REQUEST) if args[:1] == ["run"] and "-i" in args else "",
    }
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.connect(path)
            conn.sendall((json.dumps(request) + "\n").encode())
            conn.shutdown(socket.SHUT_WR)
            with conn.makefile() as stream:
                for raw in stream:
                    frame = json.loads(raw)
                    if "stdout" in frame:
                        print(frame["stdout"], end="", flush=True)
                    if "stderr" in frame:
                        print(frame["stderr"], end="", file=sys.stderr, flush=True)
                    if "exit" in frame:
                        return frame["exit"]
    except OSError:
        print("Agent runner is unavailable.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    path = os.environ.get("CINIPAL_AGENT_RUNNER_SOCKET", RUNTIME_SOCKET)
    if sys.argv[1:2] == ["--serve"]:
        run_server(path)
    else:
        sys.exit(run_client(path, sys.argv[1:]))
