"""Rung 2: the agent alone. One real `investigate` turn, then checks 6 and 7 on its JSON result.

    python agent_check.py

It starts the fault, waits for the alert, and runs the agent with `docker run` as spec 4.4 says.
No Slack. Exit codes: 0 pass, 1 a check failed, 2 the environment was not ready.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

from lib.config import ALERT_NAME, env, load_dotenv, redact, service_urls
from lib.diagnosis import check_evidence, check_root_cause
from lib.grafana import AlertWatch
from lib.report import FAIL, PASS, Report, poll
from lib.services import healthy, post

TURN_TIMEOUT = 240  # the limit of check 5


def run_turn(incident_id: str, stdin: dict) -> tuple[int, list[str]]:
    cmd = [
        "docker", "run", "--rm", "-i", "--name", f"cinipal-agent-{incident_id}-investigate",
        "--network", "cinipal_default",
        "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "AGENT_MODEL", "-e", "AGENT_MODE",
        "-e", "LOKI_URL", "-e", "PROM_URL", "-e", "GRAFANA_URL",
        "-v", f"cinipal-agent-state-{incident_id}:/state",
        "cinipal-agent:latest", "investigate",
    ]
    child_env = {**os.environ, "AGENT_MODE": "real", "AGENT_MODEL": env("AGENT_MODEL", "sonnet")}
    child_env.pop("ANTHROPIC_API_KEY", None)
    proc = subprocess.run(cmd, input=json.dumps(stdin), capture_output=True, text=True,
                          env=child_env, timeout=TURN_TIMEOUT)
    return proc.returncode, proc.stdout.splitlines() + [f"[stderr] {line}" for line in proc.stderr.splitlines()[-20:]]


def main() -> int:
    load_dotenv()
    urls = service_urls()
    report = Report("agent-real")
    alert = AlertWatch(urls["grafana"], ALERT_NAME)
    extra: dict = {"alert-states.json": alert.samples}

    def finish(outcome: str, code: int) -> int:
        report.write(extra, outcome)
        return code

    def not_ready(why: str) -> int:
        print(f"ENVIRONMENT NOT READY: {why}", flush=True)
        report.notes.append(why)
        return finish("environment not ready", 2)

    for key in ("CLAUDE_CODE_OAUTH_TOKEN", "LOKI_URL", "PROM_URL"):
        if not env(key):
            return not_ready(f"{key} is empty")
    os.environ.setdefault("GRAFANA_URL", urls["grafana"])
    if subprocess.run(["docker", "image", "inspect", "cinipal-agent:latest"], capture_output=True).returncode != 0:
        return not_ready("image cinipal-agent:latest not found")
    for name, path in (("orders_sync", "/healthz"), ("grafana", "/api/health")):
        good, why = healthy(urls[name] + path)
        if not good:
            return not_ready(f"{name} not healthy: {why}")

    print("Step 0 and 1: reset, then fault", flush=True)
    if post(urls["orders_sync"] + "/admin/reset").status_code >= 300:
        return not_ready("POST /admin/reset failed")
    t_fault = time.time()
    if post(urls["orders_sync"] + "/admin/fault/nightly-price-import").status_code >= 300:
        return not_ready("POST fault failed")
    if not poll(t_fault + 90, lambda: alert.state() == "firing"):
        return not_ready(f"alert {ALERT_NAME} did not fire in 90 s")

    started = datetime.now(timezone.utc)
    incident_id = "e2e" + started.strftime("%m%d%H%M%S")
    stdin = {
        "incident_id": incident_id,
        "channel_name": f"inc-{started.strftime('%m%d-%H%M%S')}-stale-prices",
        # Only what Grafana sends: rule name, labels, value, time. No answer.
        "alert_text": f"[FIRING:1] {ALERT_NAME} (service=orders-sync severity=critical) "
                      f"orders_sync_stale_price_ratio > 0.2 since {started.isoformat()}",
        "started_at": started.isoformat(),
    }
    print(f"Agent turn investigate for {incident_id} (limit {TURN_TIMEOUT}s)", flush=True)
    t0 = time.time()
    try:
        code, lines = run_turn(incident_id, stdin)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", f"cinipal-agent-{incident_id}-investigate"], capture_output=True)
        report.record(5, "Agent turn finished", FAIL, time.time() - t0, TURN_TIMEOUT, "timeout")
        return finish("fail", 1)
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", f"cinipal-agent-state-{incident_id}"], capture_output=True)
    seconds = time.time() - t0
    extra["agent-stream.json"] = [redact(line) for line in lines]

    last = None
    for line in reversed(lines):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("type") == "cinipal_result":
            last = obj
            break
    extra["agent-result.json"] = last
    if not last or not last.get("ok"):
        why = "no cinipal_result line" if not last else f"ok=false: {last.get('error')}"
        report.record(5, "Agent turn finished", FAIL, seconds, TURN_TIMEOUT, f"exit {code}; {why}")
        return finish("fail", 1)
    if last.get("auth") != "subscription":
        report.record(5, "Agent turn finished", FAIL, seconds, TURN_TIMEOUT, f"auth={last.get('auth')!r}")
        return finish("fail", 1)
    report.record(5, "Agent turn finished", PASS, seconds, TURN_TIMEOUT, f"session {last.get('session_id')}")

    result = last.get("result")
    good, note = check_root_cause(result)
    report.record(6, "Root cause is right (price-cache, trigger price-import)", PASS if good else FAIL, note=note)
    if not good:
        return finish("fail", 1)
    good, note, details = check_evidence(result, urls["loki"], t_fault - 5, time.time() + 5)
    extra["evidence-check.json"] = details
    report.record(7, "Evidence log excerpts exist in Loki for this run", PASS if good else FAIL, note=note)
    if not good:
        return finish("fail", 1)
    print("RUNG 2 PASSED", flush=True)
    return finish("pass", 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"ENVIRONMENT NOT READY: {type(e).__name__}: {e}", flush=True)
        sys.exit(2)
