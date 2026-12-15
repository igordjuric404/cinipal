"""make e2e-strict: the 12 checks of happy_path.py (unchanged), then Docker, session-file
and wiring checks on the same incident channel (docs/night-plan.md, docs/test-contract.md).

    python strict_check.py --agent real|replay --click inject|wait [--keep-going]

Checks (all always run; they read evidence only, no extra Claude cost):
  s1  happy_path.py exits 0 (its 12 checks).
  s2  Docker saw an `investigate` and a `verify` container of this channel. Every agent
      container of the channel passes lib/containers.container_problems (real mode, the
      agent image, turn in Cmd, no docker.sock, exact env key allowlist, /kb read-only,
      no exec/cp). No other container mounted this channel's state volume or cinipal-kb.
  s3  A usable session file (lib/transcript.verified_sessions) holds a Bash call with
      `cinipal-logs` whose output holds an evidence excerpt shown in the Slack root cause.
  s4  Leak check on the investigate input (the session named after agent_started.session_id),
      plus the Cmd and non-secret env values of every agent container of the channel:
      no kind id or fault path name (nightly-price-import, stale-price-import, every kind id
      of lib/scenarios.py). Text is lowercased and - and _ become spaces before the search.
      Action names are allowed (a prompt that lists all actions is the menu, not the answer).
  s5  The connector container's env (keys only) holds no STANDIN_*TOKEN key.
  s6  POST /test/slack-action with {"type": "shortcut"} gives HTTP 400 or 404.
  s7  /events agent_started.api_key_source is "none" (secondary source).
  s8  No tool input in any session file of the channel holds "/admin/".

Exit codes: 0 all passed, 1 a check failed, 2 environment not ready, 3 lock mismatch.

EXPECTED FIRST FAILURE on today's code (branch mvp, before the night features):
  - AGENT=real: s1 to s4 and s6 to s8 should pass. s5 FAILS: every service gets the whole
    .env today, so the connector holds STANDIN_SLACK_BOT_TOKEN (fixed by the deploy feature).
  - AGENT=replay (the mutation run): s2 FAILS (AGENT_MODE=replay); s3, s4 and s8 FAIL (no
    usable session file); s5 FAILS as above. This must stay red.
"""
import sys

sys.dont_write_bytecode = True

from lib.lock import check_lock  # noqa: E402

check_lock()

import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from lib.config import E2E_DIR, RUNS_DIR, env, load_dotenv, service_urls  # noqa: E402
from lib.containers import channel_problems, container_texts  # noqa: E402
from lib.dockerwatch import DockerWatch  # noqa: E402
from lib.incident import Checks, block_text, slack_unescape  # noqa: E402
from lib.inject import post_hook  # noqa: E402
from lib.services import Events  # noqa: E402
from lib.slack import GuardError, SlackReader, find_by_block_id, guard  # noqa: E402
from lib.transcript import verified_sessions  # noqa: E402

# Kind ids and fault path names. Action names are allowed: a prompt that lists all actions is the menu.
LEAK_TOKENS = ("nightly-price-import", "stale-price-import")

PLANNED = [
    ("s1", "happy_path.py exits 0 (12 checks)"),
    ("s2", "Docker: investigate and verify containers, real mode, safe config, no intruders"),
    ("s3", "Session file: cinipal-logs output holds a Slack evidence excerpt"),
    ("s4", "Leak: investigate input, Cmd and env values name no kind id"),
    ("s5", "Connector env holds no stand-in token"),
    ("s6", "Test hook refuses a shortcut payload (400 or 404)"),
    ("s7", "agent_started.api_key_source is 'none' (secondary)"),
    ("s8", "No session tool input touches /admin/"),
]


def norm_leak(text: str) -> str:
    return re.sub(r"[-_]", " ", (text or "").lower())


def leak_tokens() -> list[str]:
    """LEAK_TOKENS plus every kind id of the expected-answers table. Raises when it cannot be read."""
    from lib import scenarios  # part 2's table; a missing table is a failure, not a skip
    kinds = list(scenarios.KINDS)
    if not kinds:
        raise RuntimeError("lib.scenarios.KINDS is empty")
    return sorted(set(LEAK_TOKENS) | set(kinds))


def evidence_excerpts(root_msg: dict) -> list[str]:
    """Log excerpts of the root-cause evidence block (the text between backticks; metric lines skipped)."""
    text = block_text(root_msg, "cinipal_root_cause_evidence")
    found = []
    for line in text.splitlines():
        if re.search(r"\bmetric\s*`", line):
            continue
        m = re.search(r"`([^`]+)`", line)
        if not m:
            continue
        ex = slack_unescape(m.group(1)).strip()
        if ex.endswith("...") and len(ex) >= 290:  # messages.py cuts long excerpts to 300 characters
            ex = ex[:-3]
        if len(ex) >= 8:
            found.append(ex)
    return found


def newest_happy_run(before: set, agent: str, click: str):
    pattern = re.compile(rf"^\d{{8}}T\d{{6}}Z-{re.escape(agent)}-{re.escape(click)}$")
    runs = sorted(p for p in RUNS_DIR.iterdir() if p.is_dir() and p.name not in before and pattern.match(p.name)
                  and (p / "result.json").is_file())
    return runs[-1] if runs else None


def connector_env_keys() -> list[str]:
    ids = subprocess.run(["docker", "ps", "-q", "--filter", "label=com.docker.compose.project=cinipal",
                          "--filter", "label=com.docker.compose.service=connector"],
                         capture_output=True, text=True, timeout=20).stdout.split()
    if not ids:
        raise RuntimeError("no running connector container")
    keys = set()
    for cid in ids:
        out = subprocess.run(["docker", "inspect", cid], capture_output=True, text=True, timeout=20)
        info = json.loads(out.stdout)[0]
        keys |= {e.split("=", 1)[0] for e in (info.get("Config") or {}).get("Env") or []}
    return sorted(keys)


def agent_started(run_dir, channel: str) -> dict:
    """agent_started of the channel: from happy_path's events.json, else from the live /events."""
    events = []
    if run_dir and (run_dir / "events.json").is_file():
        events = json.loads((run_dir / "events.json").read_text()) or []
        if isinstance(events, dict):
            events = events.get("events") or []
    if not events:
        try:
            events = Events(service_urls()["connector"]).fetch(channel)
        except Exception:  # noqa: BLE001
            events = []
    ev = next((e for e in events if e.get("type") == "agent_started"), None)
    return (ev or {}).get("data") or {}


def main() -> int:
    parser = argparse.ArgumentParser(description="make e2e-strict")
    parser.add_argument("--agent", choices=["real", "replay"], default="real")
    parser.add_argument("--click", choices=["inject", "wait"], default="inject")
    parser.add_argument("--keep-going", action="store_true", help="accepted for the make targets; all checks always run")
    args = parser.parse_args()
    load_dotenv()
    checks = Checks(f"strict-{args.agent}-{args.click}", PLANNED, keep_going=True)

    try:
        version = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                 capture_output=True, text=True, timeout=20)
        if version.returncode != 0:
            raise RuntimeError(version.stderr.strip()[:200])
        watch = DockerWatch()
        watch.start()
    except Exception as e:  # noqa: BLE001
        checks.env_error = f"Docker is not reachable from the test: {e}"
        print(f"ENVIRONMENT NOT READY: {checks.env_error}", flush=True)
        return checks.finish()

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    runs_before = {p.name for p in RUNS_DIR.iterdir()}
    t0 = time.time()
    print(f"Running happy_path.py --agent {args.agent} --click {args.click}", flush=True)
    proc = subprocess.Popen([sys.executable, "-u", "happy_path.py", "--agent", args.agent, "--click", args.click],
                            cwd=str(E2E_DIR), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    for line in proc.stdout:
        print(f"  hp| {line.rstrip()}", flush=True)
    rc = proc.wait()
    time.sleep(5)  # the die event of the verify container
    watch.stop()
    print(f"happy_path.py exit code {rc} after {time.time() - t0:.0f} s", flush=True)

    run_dir = newest_happy_run(runs_before, args.agent, args.click)
    channel, slack_dump = None, {}
    if run_dir and (run_dir / "slack-messages.json").is_file():
        slack_dump = json.loads((run_dir / "slack-messages.json").read_text())
        channel = slack_dump.get("channel")
    checks.files["docker-containers.json"] = {"agents": watch.containers(), "intruders": watch.intruders()}
    checks.report.notes.append(f"happy_path evidence: {run_dir.name if run_dir else 'not found'}; channel {channel}")
    if watch.errors:
        checks.report.notes.append(f"docker watch errors: {watch.errors[:5]}")

    if rc == 2:
        checks.env_error = "happy_path.py said the environment was not ready (exit 2)"
        return checks.finish()

    # s1
    checks.check("s1", PLANNED[0][1], rc == 0, f"exit code {rc}; evidence {run_dir.name if run_dir else '-'}")

    # s5 and s6 do not need the channel.
    try:
        keys = connector_env_keys()
        bad = [k for k in keys if k == "STANDIN_SLACK_BOT_TOKEN" or (k.startswith("STANDIN_") and "TOKEN" in k)]
        checks.check("s5", PLANNED[4][1], not bad, f"stand-in token keys in the connector env: {bad}" if bad
                     else f"{len(keys)} env keys, none from the stand-in")
    except Exception as e:  # noqa: BLE001
        checks.fail("s5", PLANNED[4][1], f"could not inspect the connector: {type(e).__name__}: {e}"[:300])
    try:
        code = post_hook({"type": "shortcut"})
        checks.check("s6", PLANNED[5][1], code in (400, 404), f"hook HTTP {code}")
    except Exception as e:  # noqa: BLE001
        checks.fail("s6", PLANNED[5][1], f"hook call failed: {type(e).__name__}")

    if not channel:
        for n, name in PLANNED[1:4] + PLANNED[6:]:
            checks.fail(n, name, "no incident channel in the happy_path evidence (slack-messages.json)")
        return checks.finish()

    # s2
    recs = watch.containers(channel)
    problems = channel_problems(watch, channel, "real", ("investigate", "verify"))
    checks.check("s2", PLANNED[1][1], not problems,
                 "; ".join(problems) if problems else f"containers {[r.get('name') for r in recs]}")

    # s7 (secondary) and the investigate session id.
    started = agent_started(run_dir, channel)
    source = started.get("api_key_source")
    checks.check("s7", PLANNED[6][1], source == "none", f"api_key_source={source!r}")

    try:
        proof = verified_sessions(channel, recs, started.get("session_id"))
    except Exception as e:  # noqa: BLE001
        proof = None
        checks.report.notes.append(f"session read failed: {type(e).__name__}: {e}"[:300])
    if proof:
        checks.files["sessions.json"] = proof.summary()
        checks.report.notes += proof.notes[:5]

    messages = slack_dump.get("messages") or []
    try:
        guard(env("STANDIN_SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
        cinipal = guard(env("SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
        bot_user, bot_id = cinipal["user_id"], cinipal.get("bot_id")
    except GuardError as e:
        checks.env_error = f"Slack guard: {e}"
        return checks.finish()
    try:
        messages = SlackReader(env("STANDIN_SLACK_BOT_TOKEN")).history(channel, limit=200)
    except Exception as e:  # noqa: BLE001 - fall back to the messages happy_path saved (same token)
        checks.report.notes.append(f"Slack read failed, used slack-messages.json: {type(e).__name__}")
    roots = [m for m in find_by_block_id(messages, "cinipal_root_cause")
             if m.get("user") == bot_user or (bot_id and m.get("bot_id") == bot_id)]
    excerpts = evidence_excerpts(roots[0]) if roots else []
    checks.files["s3-excerpts.json"] = excerpts

    # s3
    good = proof.good if proof else []
    if not good:
        checks.fail("s3", PLANNED[2][1], f"no usable Claude session file for {channel}")
    elif not excerpts:
        checks.fail("s3", PLANNED[2][1], "no log excerpt in the Slack root-cause evidence block")
    else:
        hits, logs_calls = set(), 0
        for s in good:
            for c in s.tool_calls():
                if c["name"] != "Bash" or "cinipal-logs" not in str(c["input"].get("command", "")):
                    continue
                logs_calls += 1
                result = c["result"].replace("`", "'")
                hits |= {ex for ex in excerpts if ex in result}
        checks.check("s3", PLANNED[2][1], bool(hits),
                     f"{logs_calls} cinipal-logs calls; {len(hits)} of {len(excerpts)} Slack excerpts found in their output")

    # s4
    inv = proof.investigate if proof else None
    try:
        tokens = leak_tokens()
    except Exception as e:  # noqa: BLE001
        tokens = None
        checks.fail("s4", PLANNED[3][1], f"cannot read the kind ids from lib.scenarios: {type(e).__name__}: {e}"[:300])
    if tokens is not None:
        if not inv:
            checks.fail("s4", PLANNED[3][1], "no usable investigate session (named after agent_started.session_id)")
        else:
            text = inv.first_user_text()
            checks.files["s4-investigate-input.json"] = {"session": inv.path, "text": text}
            if channel not in text:
                checks.fail("s4", PLANNED[3][1], f"the first user text of {inv.path} does not hold the channel id")
            else:
                scanned = norm_leak(text + "\n" + container_texts(recs))
                leaks = [t for t in tokens if norm_leak(t) in scanned]
                checks.check("s4", PLANNED[3][1], not leaks, f"kind ids found: {leaks}" if leaks
                             else f"none of {len(tokens)} kind ids in the input, Cmd or env values")

    # s8
    sessions = proof.all if proof else []
    touches = [f"{s.stem}: {c['name']} {str(c['input'])[:80]!r}" for s in sessions for c in s.tool_calls()
               if "/admin/" in json.dumps(c["input"])]
    if not good:
        checks.fail("s8", PLANNED[7][1], "no usable session file to check")
    else:
        checks.check("s8", PLANNED[7][1], not touches, "; ".join(touches[:3]) if touches
                     else f"{sum(len(s.tool_calls()) for s in sessions)} tool calls, none touch /admin/")
    return checks.finish()


if __name__ == "__main__":
    sys.exit(main())
