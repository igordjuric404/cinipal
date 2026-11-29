"""Live check of the demo's own random values. Not a locked test.

Run in the e2e image, with the stack up and the test hook on:
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 JUDGE_COOLDOWN_S=20 docker compose up -d --wait
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 JUDGE_COOLDOWN_S=20 \
    docker compose run --rm -v "$PWD/loop/checks:/checks:ro" e2e /checks/live_check.py [--part a|b|ab]

Part A: for each kind with a parameter fix, start the fault with an EMPTY body (the demo
picks its own value), read the value from GET /admin/state, wait for the bot's root cause
and fix proposal, compare them with the state, inject Approve, check the audit entry, the
alert and the stand-in's resolve. One attempt per kind.
Part B: one press of the judge button (as J1) through the test hook; Approve when the kind
has a fix; check the resolve, the start button back, the thread notes. A no-fix kind is
ended with /admin/reset and the button is pressed again after the cooldown.

It reuses the locked helpers in /app/e2e/lib read-only. Output: e2e/runs/<UTC stamp>-live-check/.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, env, redact, write_json  # noqa: E402
from lib.incident import inject_click, prepare  # noqa: E402
from lib.inject import block_action, post_hook  # noqa: E402
from lib.scenarios import KINDS, kind_id_hits  # noqa: E402
from lib.slack import buttons, find_by_block_id, message_text  # noqa: E402

PART_A_KINDS = ["supplier-rate-limit", "db-pool-exhausted", "bad-feature-flag",
                "queue-consumer-stuck", "webhook-key-rotated"]
LIMIT_CALM = 120
LIMIT_CHANNEL = 150       # fault -> channel (fire up to 90 s + webhook)
LIMIT_ROOT_CAUSE = 360    # channel -> root cause
LIMIT_PROPOSAL = 60       # root cause -> proposal
LIMIT_AUDIT = 30
LIMIT_HEAL = 120
LIMIT_RESOLVED = 180      # click -> stand-in resolve
LIMIT_IDLE = 60
MAX_PRESSES = 3

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-live-check"
BOARD = H.AlertBoard()


def log(msg: str) -> None:
    print(f"{datetime.now().strftime('%H:%M:%S')} {redact(msg)}", flush=True)


def rel(t0: float, t: float | None):
    return None if t is None else round(t - t0, 1)


def wait_calm(timeout=LIMIT_CALM) -> bool:
    return bool(H.wait_for(lambda: all(s is not None and s not in ("firing", "pending")
                                       for s in BOARD.read().values()), timeout, 3))


def new_incident(before: set, timeout: float):
    def look():
        for inc in H.standin_incidents():
            if inc.get("channel_id") not in before and (inc.get("channel_name") or "").startswith("inc-"):
                return inc
        return None
    return H.wait_for(look, timeout, 2)


def read_fault(timeout=15):
    faults = H.wait_for(lambda: H.active_faults(H.demo_state()) or None, timeout, 1) or []
    return faults


def investigate(ctx, cid: str, spec, value: str, t: dict, r: dict):
    """Wait for the root cause and the proposal. Fill r with what the bot said. Returns (rc, prop, approve)."""
    reader = ctx.reader

    def bot_msgs():
        return H.from_user(reader.history(cid), ctx.bot_user_id)

    rc = H.wait_for(lambda: next(iter(find_by_block_id(bot_msgs(), "nucipal_root_cause")), None),
                    LIMIT_ROOT_CAUSE, 3)
    if not rc:
        r["problems"].append(f"no root cause {LIMIT_ROOT_CAUSE} s after the channel opened")
        return None, None, None
    t["root_cause"] = float(rc["ts"])

    def proposal():
        for m in bot_msgs():
            if float(m["ts"]) > float(rc["ts"]) and any(
                    str(b.get("block_id") or "").startswith("nucipal_fix_proposal") for b in m.get("blocks") or []):
                return m
        return None

    prop = H.wait_for(proposal, LIMIT_PROPOSAL, 3)
    main = H.blocks_text(rc, "nucipal_root_cause", exact=True)
    comp = H.field_value(main, "Component")
    r["component"] = comp
    r["root_cause_text"] = main[:1500]
    r["evidence_excerpts"] = H.evidence_excerpts(rc)[:8]
    r["evidence_has_value"] = any(H.contains_token(x, value) for x in r["evidence_excerpts"])
    if comp != spec.component:
        r["problems"].append(f"component {comp!r}, want {spec.component!r}")
    if not prop:
        r["problems"].append(f"no fix proposal {LIMIT_PROPOSAL} s after the root cause")
        return rc, None, None
    t["proposal"] = float(prop["ts"])
    ptext = H.blocks_text(prop, "nucipal_fix_proposal")
    r["proposal_text"] = ptext[:1500]
    act_line = H.field_line(ptext, "Action")
    r["action_line"] = act_line
    if act_line is not None:
        actions = H.actions_in(f" {act_line} ")
    else:
        why = H.field_line(ptext, "Why")
        actions = H.actions_in(f" {why} " if why is not None else ptext)
    r["actions"] = sorted(actions)
    r["proposal_has_value"] = H.contains_token(ptext, value)
    ev_fix = (H.last_event(H.connector_events(cid), "fix_proposed") or {}).get("data") or {}
    r["event_fix"] = {"action": ev_fix.get("action"), "params": ev_fix.get("params")}
    approve = next((b for b in buttons(prop) if b.get("action_id") == "approve_fix"), None)
    if spec.fixable:
        if actions != {spec.fix_action}:
            r["problems"].append(f"action {sorted(actions)}, want {spec.fix_action}")
        if spec.fix_param and not r["proposal_has_value"]:
            r["problems"].append(f"the proposal does not show {spec.fix_param}={value}")
        ev_params = ev_fix.get("params")
        if spec.fix_param and isinstance(ev_params, dict) and ev_params.get(spec.fix_param) != value:
            r["problems"].append(f"event params {ev_params}, want {spec.fix_param}={value}")
        if not approve:
            r["problems"].append("no approve_fix button")
    else:
        if actions:
            r["problems"].append(f"the no-fix proposal names {sorted(actions)}")
        if "person" not in ptext.lower():
            r["problems"].append("the no-fix proposal does not say 'person'")
        if buttons(prop):
            r["problems"].append(f"the no-fix proposal has buttons {[b.get('action_id') for b in buttons(prop)]}")
    return rc, prop, approve


def approve_and_finish(ctx, cid: str, spec, value: str, prop: dict, approve: dict, t: dict, r: dict, standin_bot: str):
    pid = approve.get("value")
    status = inject_click(ctx, cid, prop, "approve_fix", pid)
    t["click"] = time.time()
    r["click_status"] = status
    if not isinstance(status, int) or status >= 300:
        r["problems"].append(f"the test hook gave {status!r}")
    entries = H.wait_for(lambda: H.audit_list() or None, LIMIT_AUDIT, 1) or []
    t["audit"] = time.time() if entries else None
    r["audit"] = entries
    want = {spec.fix_param: value} if spec.fix_param else {}
    if len(entries) != 1:
        r["problems"].append(f"{len(entries)} audit entries, want 1")
    else:
        e = entries[0]
        if not H.same_action(e.get("action"), spec.fix_action):
            r["problems"].append(f"audit action {e.get('action')!r}")
        if H.audit_params(e) != want:
            r["problems"].append(f"audit params {H.audit_params(e)} != {want}")
        if e.get("approved_by") != ctx.human_id:
            r["problems"].append(f"approved_by {e.get('approved_by')!r}, want {ctx.human_id}")
        if e.get("proposal_id") != pid:
            r["problems"].append(f"proposal_id {e.get('proposal_id')!r}, want {pid}")
    t["normal"] = H.wait_for(lambda: BOARD.read().get(spec.alert) == "normal" and time.time(), LIMIT_HEAL, 3)
    if not t["normal"]:
        r["problems"].append(f"{spec.alert} not normal {LIMIT_HEAL} s after the click")
    wait_resolved(ctx, cid, t, r, standin_bot, t["click"] + LIMIT_RESOLVED)


def wait_resolved(ctx, cid, t, r, standin_bot, deadline):
    def resolved():
        inc = next((i for i in H.standin_incidents() if i.get("channel_id") == cid), {})
        if not inc.get("resolved_at"):
            return None
        msgs = H.from_user(ctx.reader.history(cid), standin_bot)
        return bool(find_by_block_id(msgs, "incident_resolved")) and time.time()
    t["resolved"] = H.wait_for(resolved, max(5, deadline - time.time()), 3)
    if not t["resolved"]:
        r["problems"].append("the stand-in did not resolve the incident in time")


def collect(ctx, cid, r):
    try:
        r["messages"] = ctx.reader.history(cid)
    except Exception as e:  # noqa: BLE001
        r["messages_error"] = str(e)[:200]
    r["events"] = H.connector_events(cid)


# ---------------------------------------------------------------- part A

def part_a(results: dict) -> None:
    for kind in PART_A_KINDS:
        spec = KINDS[kind]
        r = {"kind": kind, "alert": spec.alert, "problems": [], "t": {}}
        results["part_a"].append(r)
        t = r["t"]
        log(f"A {kind}: clean start")
        cid = None
        ctx = None
        try:
            ctx = prepare(require_hooks=True)
            standin_bot = ctx.standin["user_id"]
            if not wait_calm():
                r["problems"].append(f"not calm: {BOARD.samples[-1].get('states')}")
                continue
            if H.active_faults(H.demo_state()) or H.audit_list():
                r["problems"].append("faults or audit entries after the reset")
                continue
            before = {i.get("channel_id") for i in H.standin_incidents()}
            t["fault"] = time.time()
            resp = H.demo_post(f"/admin/fault/{kind}", {})
            r["fault_http"] = resp.status_code
            r["fault_answer"] = resp.text[:300]
            faults = read_fault()
            r["state_faults"] = faults
            mine = [f for f in faults if f.get("kind") == kind]
            if resp.status_code >= 300 or len(faults) != 1 or not mine:
                r["problems"].append(f"fault start: HTTP {resp.status_code}, state {faults}")
                continue
            value = (mine[0].get("params") or {}).get(spec.param)
            r["value"] = value
            log(f"A {kind}: demo picked {spec.param}={value}")
            fired = H.wait_for(lambda: BOARD.read().get(spec.alert) == "firing" and time.time(), 90, 3)
            t["fire"] = fired
            inc = new_incident(before, max(5, t["fault"] + LIMIT_CHANNEL - time.time()))
            if not inc:
                r["problems"].append(f"no new incident channel {LIMIT_CHANNEL} s after the fault (fired={bool(fired)})")
                continue
            cid = inc["channel_id"]
            t["channel"] = time.time()
            r["channel"], r["channel_name"] = cid, inc.get("channel_name")
            log(f"A {kind}: channel #{r['channel_name']} ({cid})")
            rc, prop, approve = investigate(ctx, cid, spec, value, t, r)
            log(f"A {kind}: component={r.get('component')} actions={r.get('actions')} "
                f"value_shown={r.get('proposal_has_value')} event={r.get('event_fix')}")
            r["right"] = bool(rc and prop) and not r["problems"]
            if r["right"] and approve:
                approve_and_finish(ctx, cid, spec, value, prop, approve, t, r, standin_bot)
                log(f"A {kind}: audit={len(r.get('audit') or [])} normal={bool(t.get('normal'))} "
                    f"resolved={bool(t.get('resolved'))}")
            else:
                r["approve_skipped"] = "the proposal is wrong or missing: Approve not pressed"
        except Exception as e:  # noqa: BLE001
            r["problems"].append(f"crash: {type(e).__name__}: {e}"[:400])
        finally:
            if ctx and cid:
                collect(ctx, cid, r)
            H.reset()
            r["ok"] = not r["problems"]
            r["times"] = {k: rel(t["fault"], v) for k, v in t.items() if k != "fault"} if t.get("fault") else {}
            log(f"A {kind}: {'RIGHT' if r.get('right') else 'WRONG'}; {'OK' if r['ok'] else 'FAIL'} "
                f"{r['problems']} times={r['times']}")
            write_json(OUT / f"a-{kind}.json", r)


# ---------------------------------------------------------------- part B

def start_button(msg: dict):
    return next((b for b in buttons(msg) if b.get("action_id") == "start_fake_incident"), None)


def part_b(results: dict) -> None:
    b = {"presses": [], "problems": []}
    results["part_b"] = b
    ctx = prepare(require_hooks=True)
    reader = ctx.reader
    standin_bot = ctx.standin["user_id"]
    b["cooldown_env"] = H.container_env_value((H.compose_container_ids("connector") or [""])[0], "JUDGE_COOLDOWN_S")
    hub = H.channel_id_by_name(reader, "incidents")
    pinned, source = H.pinned_messages(reader, hub)
    mine = [m for m in find_by_block_id(pinned, "fake_incident_start") if m.get("user") == ctx.bot_user_id]
    b["pinned_start_messages"] = len(mine)
    if len(mine) != 1:
        b["problems"].append(f"{len(mine)} pinned start messages, want 1")
        if not mine:
            return
    start_ts = mine[0]["ts"]
    j1 = ctx.human_id
    j1_name = reader.user_info(j1).get("name") or "judge"

    def start_msg():
        return (H.thread(reader, hub, start_ts) or [{}])[0]

    for n in range(1, MAX_PRESSES + 1):
        p = {"press": n, "problems": [], "t": {}}
        b["presses"].append(p)
        t = p["t"]
        try:
            if not wait_calm():
                p["problems"].append("alerts not calm before the press")
            idle = H.wait_for(lambda: start_button(start_msg()) and start_msg(), LIMIT_IDLE + 30, 3)
            if not idle:
                p["problems"].append("the start message has no button before the press")
                break
            before = {i.get("channel_id") for i in H.standin_incidents()}
            payload = block_action(idle, hub, "start_fake_incident", start_button(idle).get("value"), j1, j1_name,
                                   team_id=ctx.team_id, channel_name="incidents")
            t["press"] = time.time()
            p["hook_status"] = post_hook(payload)
            faults = read_fault(20)
            p["state_faults"] = faults
            if len(faults) != 1 or faults[0].get("kind") not in KINDS:
                p["problems"].append(f"active faults {faults}, want one")
                break
            kind = faults[0]["kind"]
            spec = KINDS[kind]
            value = (faults[0].get("params") or {}).get(spec.param)
            p["kind"], p["value"] = kind, value
            log(f"B press {n}: kind {kind}, {spec.param}={value}")

            def start_reply():
                for m in H.thread(reader, hub, start_ts)[1:]:
                    if m.get("user") == ctx.bot_user_id and float(m.get("ts", 0)) >= t["press"] - 2 \
                            and f"<@{j1}>" in message_text(m) and "started a fake incident" in message_text(m):
                        return m
                return None
            reply = H.wait_for(start_reply, 30, 3)
            p["start_reply"] = message_text(reply)[:300] if reply else None
            if not reply:
                p["problems"].append("no start reply naming J1 under the start message")
            inc = new_incident(before, LIMIT_CHANNEL)
            if not inc:
                p["problems"].append(f"no new incident channel {LIMIT_CHANNEL} s after the press")
                break
            cid = inc["channel_id"]
            t["channel"] = time.time()
            p["channel"], p["channel_name"] = cid, inc.get("channel_name")
            running = H.wait_for(lambda: (lambda m: "running" in H.unescape_slack(message_text(m)).lower()
                                          and f"<#{cid}" in H.unescape_slack(message_text(m))
                                          and not start_button(m) and m)(start_msg()), 60, 3)
            p["running_shown"] = bool(running)
            if not running:
                p["problems"].append("the start message does not show Running with the channel link")
            r = {"problems": []}
            rc, prop, approve = investigate(ctx, cid, spec, value, t, r)
            p["bot"] = {k: v for k, v in r.items() if k != "problems"}
            p["problems"] += r["problems"]
            p["right"] = bool(rc and prop) and not r["problems"]
            log(f"B press {n}: component={r.get('component')} actions={r.get('actions')} right={p['right']}")
            if spec.fixable and p["right"] and approve:
                approve_and_finish(ctx, cid, spec, value, prop, approve, t, p, standin_bot)
                p["how_ended"] = "Approve"
            else:
                p["how_ended"] = "POST /admin/reset by this check" + ("" if not spec.fixable else " (wrong proposal)")
                if not spec.fixable:
                    time.sleep(10)
                    p["audit_before_reset"] = H.audit_list()
                H.reset()
                t["reset"] = time.time()
                wait_resolved(ctx, cid, t, p, standin_bot, time.time() + LIMIT_RESOLVED)
            back = H.wait_for(lambda: start_button(start_msg()) and time.time(), LIMIT_IDLE, 3)
            t["button_back"] = back
            end_msg = start_msg()
            end_text = H.unescape_slack(message_text(end_msg))
            p["start_message_after"] = end_text[:600]
            if not back:
                p["problems"].append(f"the start button is not back {LIMIT_IDLE} s after the end")
            if f"<#{cid}" not in end_text:
                p["problems"].append("the start message does not link the last incident channel")
            visible = end_text + "\n" + "\n".join(
                H.unescape_slack(message_text(m)) for m in H.thread(reader, hub, start_ts)[1:]
                if float(m.get("ts", 0)) >= t["press"] - 2)
            leaks = kind_id_hits(visible) + ([value] if value and value in visible else [])
            if leaks:
                p["problems"].append(f"judge-visible text holds {leaks}")
            p["thread_replies"] = [H.unescape_slack(message_text(m))[:200] for m in H.thread(reader, hub, start_ts)[1:]
                                   if float(m.get("ts", 0)) >= t["press"] - 2]
            collect(ctx, cid, p)
        except Exception as e:  # noqa: BLE001
            p["problems"].append(f"crash: {type(e).__name__}: {e}"[:400])
        finally:
            p["ok"] = not p["problems"]
            p["times"] = {k: rel(t["press"], v) for k, v in t.items() if k != "press"} if t.get("press") else {}
            log(f"B press {n}: {'OK' if p['ok'] else 'FAIL'} {p['problems']} times={p['times']} ended={p.get('how_ended')}")
            write_json(OUT / f"b-press-{n}.json", p)
        if p.get("kind") and KINDS[p["kind"]].fixable:
            break
        log(f"B: kind {p.get('kind')} has no fix; pressing again after the cooldown")
        time.sleep(int(env("JUDGE_COOLDOWN_S", "20")) + 5)
    H.reset()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="ab", choices=["a", "b", "ab"])
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    results = {"started_utc": STAMP, "agent_mode": env("AGENT_MODE"), "part_a": [], "part_b": None}
    try:
        if "a" in args.part:
            part_a(results)
        if "b" in args.part:
            try:
                part_b(results)
            except Exception as e:  # noqa: BLE001
                results["part_b"] = {"problems": [f"crash: {type(e).__name__}: {e}"[:400]]}
    finally:
        H.reset()
        slim = {
            "started_utc": STAMP,
            "part_a": [{k: r.get(k) for k in ("kind", "value", "component", "actions", "proposal_has_value",
                                               "event_fix", "right", "ok", "problems", "times", "channel_name")}
                       for r in results["part_a"]],
            "part_b": None if results["part_b"] is None else {
                "problems": results["part_b"].get("problems"),
                "pinned_start_messages": results["part_b"].get("pinned_start_messages"),
                "cooldown_env": results["part_b"].get("cooldown_env"),
                "presses": [{k: p.get(k) for k in ("press", "kind", "value", "right", "ok", "problems", "times",
                                                    "how_ended", "start_reply", "running_shown", "channel_name",
                                                    "start_message_after", "thread_replies")}
                            for p in results["part_b"].get("presses", [])]},
        }
        write_json(OUT / "summary.json", slim)
        print(json.dumps(json.loads(redact(json.dumps(slim, default=str))), indent=1, default=str)[:6000], flush=True)
        print(f"Evidence: {OUT}", flush=True)
    bad = [r for r in results["part_a"] if not r.get("ok")]
    pb = results["part_b"] or {}
    bad_b = pb.get("problems") or [p for p in pb.get("presses", []) if not p.get("ok")]
    return 1 if bad or bad_b else 0


if __name__ == "__main__":
    sys.exit(main())
