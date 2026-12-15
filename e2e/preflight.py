"""Preflight checks of spec section 6 ("Preflight"). One line per check, then a table.

    python preflight.py [--click]

Runs in the e2e container or on the host. On the host it reads `.env` from the repo root.
Exit code 0 only if every required check passed; else 1.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from lib.config import FIXTURE_CLICK, REPO_ROOT, env, load_dotenv, redact, service_urls, write_json
from lib.report import FAIL, PASS, SKIPPED
from lib.slack import GuardError, SlackReader, find_by_block_id, guard, owner_user_id

KEYS = ["SLACK_TEAM_DOMAIN", "SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "STANDIN_SLACK_BOT_TOKEN", "SLACK_HUMAN_USER_ID",
        "CLAUDE_CODE_OAUTH_TOKEN", "AGENT_MODEL", "AGENT_MODE", "INCIDENT_CHANNEL_PREFIX", "STANDIN_INVITE_HUMAN",
        "E2E_TEST_HOOKS"]
PREFIXES = {"SLACK_BOT_TOKEN": "xoxb-", "SLACK_APP_TOKEN": "xapp-", "STANDIN_SLACK_BOT_TOKEN": "xoxb-",
            "CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-"}
MANIFESTS = {"SLACK_BOT_TOKEN": "cinipal.manifest.yaml", "STANDIN_SLACK_BOT_TOKEN": "incident-tool-standin.manifest.yaml"}
CLICK_WAIT_SECONDS = 10 * 60
REQUIRED = {1, 2, 3, 5, 6, 8}

results: list[dict] = []


def record(n: int, name: str, status: str, note: str = "") -> bool:
    results.append({"n": n, "name": name, "status": status, "note": redact(note)})
    print(f"[{n}] {status.upper():<7} {name}  {redact(note)}", flush=True)
    return status == PASS


def manifest_scopes(file_name: str) -> list[str]:
    """Read the `bot:` scope list of a manifest without a YAML library."""
    text = (REPO_ROOT / "slack" / file_name).read_text()
    scopes, inside = [], False
    for line in text.splitlines():
        if re.match(r"^\s+bot:\s*$", line):
            inside = True
            continue
        if inside:
            m = re.match(r"^\s+-\s+([\w:.]+)", line)
            if m:
                scopes.append(m.group(1))
            elif line.strip():
                break
    return scopes


def check1(file_keys: dict) -> bool:
    name = ".env holds each key, tokens have the right prefix"
    # On the host the keys must be in the .env file; in the container they come from env_file.
    source = file_keys if file_keys else os.environ
    problems = [f"{k} missing" for k in KEYS if k not in source]
    for key, prefix in PREFIXES.items():
        if not (env(key) or "").startswith(prefix):
            problems.append(f"{key} must start with {prefix}")
    if not env("SLACK_TEAM_DOMAIN"):
        problems.append("SLACK_TEAM_DOMAIN is empty")
    human = env("SLACK_HUMAN_USER_ID")
    if human and not re.match(r"^[UW][A-Z0-9]+$", human):
        problems.append("SLACK_HUMAN_USER_ID does not look like a user id")
    if env("AGENT_MODE", "real") not in ("real", "replay"):
        problems.append("AGENT_MODE must be real or replay")
    return record(1, name, FAIL if problems else PASS, "; ".join(problems))


def check2() -> dict | None:
    name = "Both Slack tokens pass auth.test, domain guard and manifest scopes"
    auths, problems = {}, []
    for key, manifest in MANIFESTS.items():
        try:
            auths[key] = guard(env(key) or "", env("SLACK_TEAM_DOMAIN"))
        except GuardError as e:
            record(2, name, FAIL, f"{key}: {e}")
            return None
        try:
            want = set(manifest_scopes(manifest))
        except OSError as e:
            problems.append(f"cannot read slack/{manifest}: {e}")
            continue
        missing = sorted(want - set(auths[key]["scopes"]))
        if missing:
            problems.append(f"{key} lacks scopes {missing}")
    if problems:
        record(2, name, FAIL, "; ".join(problems))
        return None
    record(2, name, PASS, f"workspace {auths['SLACK_BOT_TOKEN']['url']}")
    return auths


def connector_running() -> str | None:
    """Hard rule 6: only one Socket Mode connection. Say why we think the connector runs, or None."""
    try:
        import httpx
        health = httpx.get(service_urls()["connector"] + "/healthz", timeout=3).json()
        if health.get("socket_mode") == "connected":
            return "connector /healthz says socket_mode connected"
    except Exception:  # noqa: BLE001
        pass
    try:
        names = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True,
                               timeout=10).stdout.split()
        hits = [n for n in names if "cinipal" in n and "connector" in n]
        if hits:
            return f"container {hits[0]} is running"
    except Exception:  # noqa: BLE001
        pass
    return None


def socket_round_trip(auths: dict, want_click: bool) -> dict:
    """Checks 3 and 4. Returns {channel} so check 8 can archive it."""
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler
    from slack_sdk import WebClient

    name3 = "Slack round trip over Socket Mode, 20 history reads give no ratelimited"
    name4 = "A person clicks the button; payload saved"
    state: dict = {"channel": None}
    why = connector_running()
    if why:
        record(3, name3, FAIL, f"stop the connector first (one Socket Mode connection only): {why}")
        record(4, name4, FAIL if want_click else SKIPPED, "needs check 3" if want_click else "run with --click")
        return state

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    channel_name = f"inc-preflight-{stamp}"
    created, clicked = threading.Event(), threading.Event()
    seen: dict = {}

    app = App(token=env("SLACK_BOT_TOKEN"))

    @app.event("channel_created")
    def on_channel_created(event):
        if (event.get("channel") or {}).get("name") == channel_name:
            seen["created_at"] = time.time()
            created.set()

    @app.event("member_joined_channel")
    def on_member_joined(event):
        pass

    @app.event("message")
    def on_message(event):
        pass

    @app.action("preflight_click")
    def on_click(ack, body):
        ack()
        seen["click"] = body
        clicked.set()

    handler = SocketModeHandler(app, env("SLACK_APP_TOKEN"))
    standin = WebClient(token=env("STANDIN_SLACK_BOT_TOKEN"), timeout=15)
    cinipal = WebClient(token=env("SLACK_BOT_TOKEN"), timeout=15)
    try:
        handler.connect()
        time.sleep(2)
        t0 = time.time()
        resp = standin.conversations_create(name=channel_name, is_private=False)
        state["channel"] = channel = resp["channel"]["id"]
        if not created.wait(15):
            record(3, name3, FAIL, "no channel_created over Socket Mode within 15 s")
            record(4, name4, FAIL if want_click else SKIPPED, "needs check 3" if want_click else "run with --click")
            return state
        cinipal.conversations_join(channel=channel)
        cinipal.chat_postMessage(channel=channel, text="Preflight: one button", blocks=[
            {"type": "section", "text": {"type": "mrkdwn", "text": "Preflight check. Click the button only when asked."}},
            {"type": "actions", "block_id": "preflight_button", "elements": [
                {"type": "button", "action_id": "preflight_click", "value": "preflight",
                 "text": {"type": "plain_text", "text": "Click me"}}]},
        ])
        reader = SlackReader(env("STANDIN_SLACK_BOT_TOKEN"))
        if not find_by_block_id(reader.history(channel), "preflight_button"):
            record(3, name3, FAIL, "the stand-in token cannot read the button message")
        else:
            before = reader.ratelimited_count
            t_reads = time.time()
            for _ in range(19):  # 20 reads in total with the one above, 3 s apart
                reader.history(channel)
            limited = reader.ratelimited_count - before
            note = (f"channel_created after {seen['created_at'] - t0:.1f}s; "
                    f"20 reads in {time.time() - t_reads + 3:.0f}s; ratelimited {limited} times")
            record(3, name3, PASS if limited == 0 else FAIL, note)

        if not want_click:
            record(4, name4, SKIPPED, "run with --click")
            return state
        person = env("SLACK_HUMAN_USER_ID") or owner_user_id(reader)
        if person:
            try:
                standin.conversations_invite(channel=channel, users=person)
            except Exception as e:  # noqa: BLE001 - already in the channel is fine
                print(f"  note: invite: {e}", flush=True)
        team_id = auths["SLACK_BOT_TOKEN"]["team_id"]
        print(f"  Please click the button: https://app.slack.com/client/{team_id}/{channel}", flush=True)
        if not clicked.wait(CLICK_WAIT_SECONDS):
            record(4, name4, FAIL, f"no click within {CLICK_WAIT_SECONDS // 60} minutes")
            return state
        body = dict(seen["click"])
        body.pop("token", None)
        if body.get("response_url"):
            body["response_url"] = "https://hooks.slack.com/actions/redacted"
        FIXTURE_CLICK.parent.mkdir(parents=True, exist_ok=True)
        write_json(FIXTURE_CLICK, body)
        record(4, name4, PASS, f"saved {FIXTURE_CLICK.relative_to(REPO_ROOT)}")
        return state
    except Exception as e:  # noqa: BLE001
        done = {r["n"] for r in results}
        if 3 not in done:
            record(3, name3, FAIL, f"{type(e).__name__}: {e}")
        if 4 not in done:
            record(4, name4, FAIL if want_click else SKIPPED, "needs check 3" if want_click else "run with --click")
        return state
    finally:
        try:
            handler.close()
        except Exception:  # noqa: BLE001
            pass


def docker(*args, timeout=30, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, **kw)


def check5() -> bool:
    name = "Docker works, images are pulled or built"
    try:
        if docker("info", "--format", "{{.ServerVersion}}").returncode != 0:
            return record(5, name, FAIL, "docker info failed")
        missing = []
        if docker("image", "inspect", "cinipal-agent:latest").returncode != 0:
            missing.append("cinipal-agent:latest")
        repos = docker("images", "--format", "{{.Repository}}").stdout.split()
        if "grafana/otel-lgtm" not in repos:
            missing.append("grafana/otel-lgtm")
    except Exception as e:  # noqa: BLE001
        return record(5, name, FAIL, f"{type(e).__name__}: {e}")
    return record(5, name, FAIL if missing else PASS, f"missing: {missing}" if missing else "")


def check6() -> bool:
    name = "Claude token works in the agent image, no API key used"
    cmd = ["run", "--rm", "-i", "-e", "CLAUDE_CODE_OAUTH_TOKEN", "-e", "CLAUDE_CONFIG_DIR=/tmp/claude",
           "--entrypoint", "claude", "cinipal-agent:latest",
           "-p", "Reply with the single word: ok", "--model", env("AGENT_MODEL", "sonnet"),
           "--output-format", "stream-json", "--verbose"]
    try:
        proc = docker(*cmd, timeout=180, input="")
    except Exception as e:  # noqa: BLE001
        return record(6, name, FAIL, f"{type(e).__name__}: {e}")
    init, result = None, None
    for line in proc.stdout.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("type") == "system" and obj.get("subtype") == "init":
            init = obj
        if obj.get("type") == "result":
            result = obj
    if not result or result.get("is_error"):
        tail = redact(proc.stderr.strip()[-200:])
        return record(6, name, FAIL, f"no good result line (exit {proc.returncode}) {tail}")
    key_source = (init or {}).get("apiKeySource")
    if key_source != "none":
        return record(6, name, FAIL, f"apiKeySource={key_source!r}, want 'none'")
    return record(6, name, PASS, f"answer {str(result.get('result'))[:30]!r}, apiKeySource none")


def ssh_alias_exists(alias: str) -> bool:
    config = Path.home() / ".ssh" / "config"
    if not config.is_file():
        return False
    for line in config.read_text(errors="ignore").splitlines():
        parts = line.strip().split()
        if parts and parts[0].lower() == "host" and alias in parts[1:]:
            return True
    return False


def check7() -> str:
    name = "Remote VM cinipal-vm: SSH, Docker, 4 CPUs, 6 GB free memory"
    if not ssh_alias_exists("cinipal-vm"):
        record(7, name, SKIPPED, "no SSH alias cinipal-vm in ~/.ssh/config")
        return SKIPPED
    base = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "cinipal-vm"]
    try:
        if subprocess.run(base + ["true"], capture_output=True, timeout=30).returncode != 0:
            record(7, name, FAIL, "ssh -o BatchMode=yes cinipal-vm true failed")
            return FAIL
        probe = "docker info >/dev/null 2>&1 && echo docker=1 || echo docker=0; echo cpus=$(nproc); " \
                "echo memkb=$(awk '/MemAvailable/ {print $2}' /proc/meminfo)"
        out = subprocess.run(base + [probe], capture_output=True, text=True, timeout=30).stdout
    except Exception as e:  # noqa: BLE001
        record(7, name, FAIL, f"{type(e).__name__}: {e}")
        return FAIL
    facts = dict(re.findall(r"(\w+)=(\d+)", out))
    docker_ok, cpus, mem_gb = facts.get("docker") == "1", int(facts.get("cpus", 0)), int(facts.get("memkb", 0)) / 1024 / 1024
    good = docker_ok and cpus >= 4 and mem_gb >= 6
    record(7, name, PASS if good else FAIL, f"docker={'yes' if docker_ok else 'no'} cpus={cpus} free={mem_gb:.1f}GB")
    return PASS if good else FAIL


def check8(channel: str | None) -> bool:
    name = "Preflight channel archived"
    if not channel:
        return record(8, name, FAIL, "no preflight channel was made")
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
    try:
        WebClient(token=env("STANDIN_SLACK_BOT_TOKEN"), timeout=15).conversations_archive(channel=channel)
    except SlackApiError as e:
        if e.response.get("error") != "already_archived":
            return record(8, name, FAIL, e.response.get("error"))
    return record(8, name, PASS, channel)


def main() -> int:
    parser = argparse.ArgumentParser(description="Cinipal preflight checks")
    parser.add_argument("--click", action="store_true", help="check 4: a person clicks a button in Slack")
    args = parser.parse_args()
    file_keys = load_dotenv()

    check1(file_keys)
    auths = check2()  # hard rule 2: no other Slack call before this passes
    channel = None
    if auths:
        channel = socket_round_trip(auths, args.click)["channel"]
    else:
        record(3, "Slack round trip over Socket Mode", FAIL, "not run: check 2 failed")
        record(4, "A person clicks the button", FAIL if args.click else SKIPPED,
               "not run: check 2 failed" if args.click else "run with --click")
    check5()
    check6()
    check7()
    if auths:
        check8(channel)
    else:
        record(8, "Preflight channel archived", FAIL, "not run: check 2 failed")

    required = REQUIRED | ({4} if args.click else set())
    ok = all(r["status"] != FAIL for r in results) and all(
        any(r["n"] == n and r["status"] == PASS for r in results) for n in required)
    print("\n| # | Check | Status | Note |\n|---|---|---|---|")
    for r in sorted(results, key=lambda r: r["n"]):
        print(f"| {r['n']} | {r['name']} | {r['status']} | {r['note']} |")
    print(f"\nPREFLIGHT {'PASSED' if ok else 'FAILED'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
