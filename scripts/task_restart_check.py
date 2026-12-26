"""Real Docker, Postgres and DBOS check for M01-04 (not a locked test). No Slack and no model.

  docker compose up -d --wait postgres && make build
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/task_restart_check.py

It runs the connector's Flow (fake Slack, a fake fix call, a sleeping agent container) in a
container of the connector image, on a database of its own, and restarts that container:
  1. A standby task keeps its sandbox volume and agent session over `docker restart`.
  2. Approve after the restart resumes that session on that volume, once.
  3. A worker killed (`docker kill`) in the verify turn: DBOS runs the turn again, the fix is sent once.
  4. A worker killed while it sends the fix: the task is `failed`, the fix is not sent again.
  5. A judge timer that was due while the connector was down fires after the start, once.
  6. The sandbox volumes still exist at the end.
"""

import json
import os
import subprocess
import sys
import time
import uuid

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")
AGENT_IMAGE = os.environ.get("AGENT_IMAGE", "cinipal-agent:latest")
TAG = uuid.uuid4().hex[:8]
NAME, DB = f"cinipal-task-check-{TAG}", f"task_check_{TAG}"
SESSION = str(uuid.uuid4())

WORKER = r"""
import json, os, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

import psycopg
from app import flow as flow_mod, workflow
from app.eventlog import EventLog
from app.judge import JudgeButton
from app.store import DEFAULT_ORG_ID as ORG, PostgresStore, investigations, migrate, proposals

URL, AGENT_IMAGE, SESSION = (os.environ[k] for k in ("DATABASE_URL", "AGENT_IMAGE", "SESSION"))
migrate.apply_migrations(URL)
store = PostgresStore(URL)

def note(kind, **data):
    with psycopg.connect(URL) as c:
        c.execute("CREATE TABLE IF NOT EXISTS check_log (id serial, kind text, data jsonb)")
        c.execute("INSERT INTO check_log (kind, data) VALUES (%s, %s)", (kind, json.dumps(data)))

def turn(cid, turn, input_obj, on_line, name, timeout, volume=None):
    volume = volume or f"cinipal-agent-state-{cid}"
    note("turn", cid=cid, turn=turn, session=input_obj["session_id"], volume=volume, name=name)
    subprocess.run(["docker", "run", "--rm", "--name", name, "-v", f"{volume}:/state", "--entrypoint", "sleep",
                    AGENT_IMAGE, "4"], check=True, capture_output=True)
    note("turn_done", cid=cid, turn=turn, name=name)
    return {"ok": True, "session_id": input_obj["session_id"], "result": {"recovered": False, "summary": "s"}}

class Fix:
    status, body = 200, b"{}"

def send(method, url, **kw):
    note("fix", cid=kw["incident_id"])
    if kw["incident_id"].startswith("CSEND"):
        time.sleep(60)
    return Fix()

flow_mod.run_turn = turn
os.environ["CINIPAL_ADMIN_SLACK_IDS"] = "U1"
slack = MagicMock()
slack.chat_postMessage.side_effect = lambda **kw: {"ts": f"{time.time():.6f}"}
slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Check"}}
log = EventLog("/tmp/none.jsonl", store=store)
flow = flow_mod.Flow(slack, "UBOT", "BBOT", log, store=store)
flow.outbound = MagicMock()
flow.outbound.request.side_effect = send
judge = JudgeButton(slack, "UBOT", "BBOT", log, settings={"cooldown_s": 1, "hang_s": 8, "daily_cap": 9},
                    state_path="/tmp/judge.json", tasks=flow.tasks, on_end=flow.on_judge_end,
                    post=lambda url, body: note("post", url=url) or 200, fault_count=lambda url: 1)
flow.tasks.on_judge_timer = judge.on_timer
workflow.init_dbos(URL)
flow.tasks.resume()

def propose(cid):
    inv = flow.ensure_investigation(cid)
    investigations.assign_sandbox(store, ORG, inv, f"cinipal-agent-state-{cid}")
    flow.sessions[cid] = SESSION
    proposals.create_proposal(store, ORG, proposal_id=f"prop-{cid}", investigation_id=inv, slack_channel_id=cid,
                              slack_ts="1.1", action="rebuild_price_cache", target="orders-sync", params={})
    flow.tasks.park_fix(cid, inv, f"prop-{cid}")

def approve(cid):
    flow.on_click({"actions": [{"value": f"prop-{cid}"}], "user": {"id": "U1"}}, True)

def press(_):
    judge.on_press({"user": {"id": "U1"}, "container": {"channel_id": "CHUB", "message_ts": "1.0"}})

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        _, command, *arg = self.path.split("/")
        out = {"ok": True}
        if command == "tasks":
            out = flow.tasks.list()
        elif command == "log":
            with psycopg.connect(URL) as c:
                out = c.execute("SELECT kind, data FROM check_log ORDER BY id").fetchall()
        elif command == "events":
            out = log.get(arg[0])
        elif command != "ready":
            {"propose": propose, "approve": approve, "press": press}[command](*arg)
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps(out, default=str).encode())
    def log_message(self, *a): pass

HTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
"""


def docker(*args: str, check: bool = True, stdin: str | None = None) -> str:
    proc = subprocess.run(["docker", *args], capture_output=True, text=True, input=stdin)
    if check and proc.returncode:
        raise RuntimeError(f"docker {args[0]} failed: {proc.stderr[-800:]}")
    return proc.stdout


def psql(sql: str) -> None:
    pg = docker("ps", "-q", "--filter", "label=com.docker.compose.project=cinipal",
                "--filter", "label=com.docker.compose.service=postgres").split()
    if not pg:
        sys.exit("STOP: the postgres service does not run")
    docker("exec", pg[0], "sh", "-c", f'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c \'{sql}\'')


def call(path: str):
    code = f"import urllib.request as u; print(u.urlopen('http://127.0.0.1:8099/{path}', timeout=60).read().decode())"
    return json.loads(docker("exec", NAME, "python", "-c", code))


def wait(what: str, look, seconds: float = 60):
    end = time.time() + seconds
    while time.time() < end:
        try:
            got = look()
        except RuntimeError:
            got = None
        if got:
            return got
        time.sleep(0.5)
    raise AssertionError(f"timed out: {what}")


def task_of(cid: str) -> dict:
    return next(t for t in call("tasks") if t["payload"].get("channel") == cid)


def logged(kind: str, cid: str) -> list[dict]:
    return [d for k, d in call("log") if k == kind and d.get("cid") == cid]


def expect(ok: bool, text: str) -> None:
    if not ok:
        raise AssertionError(text)
    print(f"OK {text}", flush=True)


def start() -> None:
    docker("start", NAME)
    wait("the worker to be ready", lambda: call("ready"))


def main() -> None:
    user, password = os.environ.get("POSTGRES_USER", "cinipal"), os.environ.get("POSTGRES_PASSWORD", "cinipal")
    keep, dead, sent = f"CKEEP{TAG}", f"CDEAD{TAG}", f"CSEND{TAG}"
    psql(f"CREATE DATABASE {DB}")
    try:
        docker("create", "--name", NAME, "--network", NETWORK, "-v", "/var/run/docker.sock:/var/run/docker.sock",
               "-e", f"DATABASE_URL=postgresql://{user}:{password}@postgres:5432/{DB}", "-e", f"SESSION={SESSION}",
               "-e", f"AGENT_IMAGE={AGENT_IMAGE}", "-e", "CINIPAL_WORKER_ID=connector", IMAGE, "python", "-c", WORKER)
        start()

        for cid in (keep, dead, sent):
            call(f"propose/{cid}")
        before = task_of(keep)
        docker("restart", NAME)
        wait("the worker to be ready", lambda: call("ready"))
        after = task_of(keep)
        same = all(after[k] == before[k] for k in ("id", "sandbox_volume", "agent_session_id"))
        expect(after["state"] == "standby" and same, "a standby task keeps its volume and session over a restart")

        call(f"approve/{keep}")
        wait("the verify task to end", lambda: task_of(keep)["state"] == "done")
        turns = logged("turn", keep)
        expect([(t["session"], t["volume"]) for t in turns] == [(SESSION, before["sandbox_volume"])],
               "Approve after the restart runs one verify turn, on the same session and volume")
        resumed = [e["data"]["session_id"] for e in call(f"events/{keep}") if e["type"] == "agent_resumed"]
        expect(resumed == [SESSION], "agent_resumed names the session from before the restart")

        call(f"approve/{dead}")
        wait("the verify turn to start", lambda: logged("turn", dead))
        docker("kill", NAME)
        start()
        wait("the interrupted task to end", lambda: task_of(dead)["state"] == "done")
        done = logged("turn_done", dead)
        expect(len(logged("fix", dead)) == 1 and len(done) == 1 and done[0]["name"].endswith("-a2"),
               "a worker killed in the verify turn: the turn finishes once, the fix was sent once")

        call(f"approve/{sent}")
        wait("the fix call to start", lambda: logged("fix", sent))
        call("press/x")
        docker("kill", NAME)
        time.sleep(9)
        start()
        failed = wait("the uncertain task to fail", lambda: (t := task_of(sent))["state"] == "failed" and t)
        expect(failed["error"] == "reconcile_required" and len(logged("fix", sent)) == 1 and not logged("turn", sent),
               "a worker killed while it sent the fix: failed for a person to check, not sent again")

        timer = lambda: next(t for t in call("tasks") if t["kind"] == "judge_timer")  # noqa: E731
        wait("the judge timer to fire", lambda: timer()["state"] == "done")
        resets = [d for k, d in call("log") if k == "post" and d["url"].endswith("/admin/reset")]
        expect(len(resets) == 1, "a judge timer due while the connector was down fires once after the start")

        volumes = docker("volume", "ls", "-q").split()
        expect(all(f"cinipal-agent-state-{c}" in volumes for c in (keep, dead)), "the sandbox volumes still exist")
    except BaseException:
        print(docker("logs", "--tail", "40", NAME, check=False), file=sys.stderr)
        raise
    finally:
        docker("rm", "-f", NAME, check=False)
        docker("volume", "rm", *(f"cinipal-agent-state-{c}" for c in (keep, dead)), check=False)
        psql(f"DROP DATABASE {DB} WITH (FORCE)")
    print("PASS task_restart_check")


if __name__ == "__main__":
    main()
