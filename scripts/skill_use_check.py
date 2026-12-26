"""Live check of progressive skill use (M10-07; not a locked test).

Run with the full stack up, a real agent backend, and SKILLS_API_KEY set:
  docker compose run --rm -e SKILLS_API_KEY -v "$PWD/scripts:/checks:ro" e2e /checks/skill_use_check.py

It saves one synthetic skill whose description matches StalePrices, starts that fault, waits for
the incident investigation, and requires a matching `skill_invoked` connector event. The skill is
removed from Postgres afterwards; the demo fault is reset.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, env, write_json  # noqa: E402
from lib.incident import EnvNotReady, prepare  # noqa: E402

KEY = os.environ.get("SKILLS_API_KEY", "").strip()
PROJECT = os.environ.get("COMPOSE_PROJECT_NAME", "cinipal")
LIMIT_CHANNEL = 180
LIMIT_INVOCATION = 420


def connector_call(method: str, url: str, path: str, data: bytes | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        url + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "text/markdown"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            raw = res.read()
            return res.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}


def cleanup_skill(name: str) -> bool:
    ids = subprocess.run(
        ["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
         "--filter", "label=com.docker.compose.service=postgres"], capture_output=True, text=True).stdout.split()
    if not ids:
        return False
    path = f"skills/{name}/SKILL.md"
    sql = (f"DELETE FROM skills WHERE name = '{name}'; "
           f"DELETE FROM knowledge_versions WHERE document_id IN "
           f"(SELECT id FROM knowledge_documents WHERE path = '{path}'); "
           f"DELETE FROM knowledge_documents WHERE path = '{path}';")
    return subprocess.run(
        ["docker", "exec", ids[0], "sh", "-c", 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$0"',
         sql], capture_output=True).returncode == 0


def main() -> int:
    if not KEY:
        print("ENV NOT READY: SKILLS_API_KEY is not set", file=sys.stderr)
        return 2
    if env("AGENT_MODE", "real") == "replay":
        print("ENV NOT READY: skill activation needs AGENT_MODE=real", file=sys.stderr)
        return 2

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = RUNS_DIR / f"{stamp}-skill-use-check"
    out.mkdir(parents=True, exist_ok=True)
    suffix = uuid.uuid4().hex[:10]
    name = f"skill-use-{suffix}"
    batch = f"batch-{suffix}"
    body = (
        "When prices are stale, first prove the current incident window. Compare the price-import "
        "cache reset time with the first stale price lookup, then use the service-card fix."
    )
    text = (f"---\nname: {name}\n"
            "description: Use for StalePrices alerts and stale price cache investigations.\n"
            f"---\n\n{body}\n").encode()
    evidence = {"skill": name, "batch": batch, "problems": []}
    cid = None
    try:
        ctx = prepare(require_hooks=False)
        status, saved = connector_call("POST", ctx.urls["connector"], "/skills", text)
        evidence["save_status"] = status
        evidence["save_answer"] = saved
        if status != 201:
            evidence["problems"].append(f"skill save gave HTTP {status}: {saved}")
            return 1

        before = {i.get("channel_id") for i in H.standin_incidents()}
        response = H.start_fault("stale-price-import", {"batch": batch})
        evidence["fault_status"] = response.status_code
        if response.status_code >= 300:
            evidence["problems"].append(f"fault start gave HTTP {response.status_code}")
            return 1

        def new_channel():
            for inc in H.standin_incidents():
                if inc.get("channel_id") not in before and (inc.get("channel_name") or "").startswith("inc-"):
                    return inc.get("channel_id")
            return None

        cid = H.wait_for(new_channel, LIMIT_CHANNEL, 2)
        evidence["channel"] = cid
        if not cid:
            evidence["problems"].append(f"no incident channel within {LIMIT_CHANNEL} s")
            return 1

        def invocation():
            hits = [e for e in H.connector_events(cid)
                    if e.get("type") == "skill_invoked" and (e.get("data") or {}).get("skill_name") == name]
            return hits[-1] if hits else None

        started = time.time()
        event = H.wait_for(invocation, LIMIT_INVOCATION, 5)
        evidence["invocation_wait_s"] = round(time.time() - started, 1)
        evidence["invocation_event"] = event
        evidence["events"] = H.connector_events(cid)
        if not event:
            evidence["problems"].append(f"no skill_invoked event for {name} within {LIMIT_INVOCATION} s")
            return 1
        data = event.get("data") or {}
        missing = {"skill_name", "investigation_id", "alert_name", "turn", "at"} - set(data)
        if missing:
            evidence["problems"].append(f"skill_invoked misses {sorted(missing)}")
        if data.get("alert_name") != "StalePrices":
            evidence["problems"].append(f"alert_name {data.get('alert_name')!r}, want 'StalePrices'")
        if data.get("turn") != "investigate":
            evidence["problems"].append(f"turn {data.get('turn')!r}, want 'investigate'")
    except EnvNotReady as e:
        print(f"ENV NOT READY: {e}", file=sys.stderr)
        return 2
    except urllib.error.URLError as e:
        print(f"ENV NOT READY: {e}", file=sys.stderr)
        return 2
    finally:
        if cid:
            evidence["final_events"] = H.connector_events(cid)
        write_json(out / "skill-use.json", evidence)
        if not cleanup_skill(name):
            print(f"WARNING: remove the skill {name} by hand", file=sys.stderr)
        H.reset()

    if evidence["problems"]:
        print(f"FAIL {evidence['problems']}", file=sys.stderr)
        return 1
    print(f"SKILL USE CHECK OK: {name} invoked in {cid}; evidence {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
