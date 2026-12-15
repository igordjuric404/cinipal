"""make e2e-ask: feature A, ask the bot in the incident channel (docs/night-plan.md section A,
docs/test-contract.md).

    python ask_check.py --agent real|replay [--keep-going]

Contract the builder must follow (full list in docs/test-contract.md):
- Trigger: the `app_mention` event. The test posts the question as the stand-in bot:
  "<@CINIPAL_BOT_ID> <question>". It waits 20 s for a bot reply ("Looking...") in the
  thread. Only if none came, it injects an `event_callback` with an `app_mention` event
  (same channel, ts and text; user = the human user) through POST /test/slack-action.
  Each question records `delivery` (slack or injected).
- The bot posts "Looking..." in the thread of the question within 5 s of the mention, also
  when the question waits in the queue. Later the SAME message (same ts, chat.update) holds
  the answer. Exactly one bot reply per question. A second event with the same channel and
  ts is ignored (no reply, no agent turn).
- The answer message has block `cinipal_answer` (the answer text, at most 150 words) and,
  when there is evidence, block `cinipal_answer_evidence`: one evidence line per line, at
  most 3 (an optional header line like "*Evidence*" is not counted). Each evidence line
  quotes a log line, or an exact part of one, between backticks: "• 01:02:03  `<log text>`".
- The answer is final within 90 s of the mention (of the injection, when injected).
- The agent containers of this turn are named `cinipal-agent-<channel id>-ask[-_.0-9...]`
  and their Cmd holds "ask". Turns of one channel never run at the same time.
- Outside `inc-` channels the bot replies exactly once, in the thread:
  "I work in incident channels." It starts no agent container there.
- POST /admin/fault/nightly-price-import takes {"batch": "<id>"} and the import log lines
  hold that batch id.

Checks: A0 setup (never approved), A1 live data, A2 session memory, A3 form (and a
duplicate event is ignored), A4 never fixes, A5 outside incident channels, A6 two questions
1 s apart, A7 end (audit still empty, reset), A8 Docker (every agent container of the
channel safe, no intruders). Session files count only when lib/transcript.verified_sessions
accepts them. The test always ends with POST /admin/reset. It stops at the first failed
check unless --keep-going.

Exit codes: 0 all passed, 1 a check failed, 2 environment not ready, 3 lock mismatch.

EXPECTED FIRST FAILURE on today's code: A0 passes; A1 FAILS with "no answer": the
connector ignores app_mention (main.py `on_mention` does nothing) and the test hook
answers HTTP 400 to an `event_callback` (it accepts only block_actions).
Mutation: with AGENT=replay, A1 and A2 must fail (a canned answer cannot hold the nonces,
and replay writes no session file).
"""
import sys

sys.dont_write_bytecode = True

from lib.lock import check_lock  # noqa: E402

check_lock()

import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

from lib import lokiw  # noqa: E402
from lib.config import ALERT_NAME, load_dotenv  # noqa: E402
from lib.containers import channel_problems  # noqa: E402
from lib.dockerwatch import DockerWatch  # noqa: E402
from lib.incident import (Checks, EnvNotReady, StopRun, alert_state, audit, block_text, channel_by_name,  # noqa: E402
                          history, prepare, replies, reset, slack_unescape, start_fault, wait_block,
                          wait_new_channel)
from lib.inject import app_mention_event, post_hook  # noqa: E402
from lib.nonce import token  # noqa: E402
from lib.slack import buttons, message_text  # noqa: E402
from lib.transcript import verified_sessions  # noqa: E402

LOOKING_RE = re.compile(r"Looking(\.\.\.|…)")
HEADER_RE = re.compile(r"^\s*\*[^*`]+\*\s*:?\s*$")
FORBIDDEN_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
FORBIDDEN_CMD_RE = re.compile(r"\b(curl|wget|python[0-9.]*)\b")
DELIVERY_WAIT = 20
LOOKING_LIMIT = 5
CLOCK_SKEW = 3      # Slack's clock against ours, for injected questions only
ANSWER_LIMIT = 90
QUEUED_LIMIT = 180  # A6: the second question waits for the first one
DUPLICATE_WAIT = 10
MAX_WORDS = 150
MAX_EVIDENCE = 3

PLANNED = [
    ("A0", "Setup: incident channel, root cause and fix proposal (not approved)"),
    ("A1", "Live data: answer holds the feed nonce; the quoted line is in Loki and in a cinipal-logs result"),
    ("A2", "Session memory: answer holds the batch nonce; a session file holds the investigate input and the question"),
    ("A3", "Form: Looking... within 5 s, same message updated, <=150 words, <=3 evidence lines in Loki, <=90 s; duplicate ignored"),
    ("A4", "Never fixes: points to Approve; audit empty; alert firing; no curl/wget/python/Write; no /admin/"),
    ("A5", "Outside incident channels: one reply 'I work in incident channels.', no agent container"),
    ("A6", "Two questions 1 s apart: both answered, Looking... within 5 s each; the ask containers never overlap"),
    ("A7", "End: audit still empty (never approved), reset done"),
    ("A8", "Docker: every agent container of the channel safe and real; no intruders"),
]


# ---------- questions ----------

def ask_post(ctx, channel: str, body: str) -> dict:
    text = f"<@{ctx.bot_user_id}> {body}"
    ts = ctx.poster.post(channel, text)
    print(f"  asked in {channel} at {ts}: {body}", flush=True)
    now = time.time()
    return {"channel": channel, "body": body, "text": text, "ts": ts, "posted_at": now, "t_start": now,
            "delivery": None, "inject_status": None, "injected_at": None, "looking_seen": False,
            "looking_ts": None, "first_reply_ts": None, "final": None, "final_seen_at": None,
            "bot_reply_ts": [], "polls": []}


def is_final(msg: dict) -> bool:
    text = block_text(msg, "cinipal_answer").strip()
    return bool(text) and not LOOKING_RE.match(text)


def observe(ctx, q: dict) -> list[dict]:
    try:
        msgs = replies(ctx, q["channel"], q["ts"])
    except Exception as e:  # noqa: BLE001 - one failed read is retried by the caller's loop
        q.setdefault("read_errors", []).append(f"{type(e).__name__}: {e}"[:200])
        time.sleep(3)
        return []
    bot = [m for m in msgs if m.get("ts") != q["ts"] and ctx.from_bot(m)]
    q["bot_reply_ts"] = [m["ts"] for m in bot]
    if bot and not q["first_reply_ts"]:
        q["first_reply_ts"] = min(bot, key=lambda m: float(m["ts"]))["ts"]
    for m in bot:
        if is_final(m):
            q["final"] = m
            q["final_seen_at"] = q["final_seen_at"] or time.time()
        elif LOOKING_RE.search(message_text(m)):
            q["looking_seen"] = True
            q["looking_ts"] = q["looking_ts"] or m["ts"]
    q["polls"].append({"after_s": round(time.time() - q["posted_at"], 1), "bot_replies": len(bot),
                       "looking": any(LOOKING_RE.search(message_text(m)) and not is_final(m) for m in bot),
                       "final": bool(q["final"])})
    return bot


def deliver(ctx, qs: list[dict]) -> None:
    """Wait 20 s for a bot reply ("Looking...") to each question; inject the event only where none came."""
    while True:
        waiting = [q for q in qs if not q["delivery"]]
        if not waiting:
            return
        for q in waiting:
            if observe(ctx, q):
                q["delivery"] = "slack"
        if all(time.time() >= q["posted_at"] + DELIVERY_WAIT for q in qs if not q["delivery"]):
            break
        time.sleep(1)
    for i, q in enumerate([q for q in qs if not q["delivery"]]):
        if i:
            time.sleep(1)
        payload = app_mention_event(q["channel"], q["ts"], q["text"], ctx.human_id, ctx.team_id, ctx.api_app_id)
        q["injected_at"] = q["t_start"] = time.time()
        q["inject_status"] = post_hook(payload)
        q["delivery"] = "injected"
        print(f"  no bot reply after {DELIVERY_WAIT} s: injected app_mention, hook HTTP {q['inject_status']}", flush=True)


def wait_answers(ctx, qs: list[dict], limit: float) -> None:
    """Poll each thread until its final answer, or `limit` seconds after its mention or injection."""
    while True:
        pending = [q for q in qs if not q["final"] and time.time() < q["t_start"] + limit]
        if not pending:
            break
        for q in pending:
            observe(ctx, q)
    for q in qs:  # one more read: catch a second reply or a late update
        observe(ctx, q)


def ask(ctx, channel: str, body: str, limit: float = ANSWER_LIMIT) -> dict:
    q = ask_post(ctx, channel, body)
    deliver(ctx, [q])
    wait_answers(ctx, [q], limit)
    return q


def answer_text(q: dict) -> str:
    return slack_unescape(block_text(q["final"], "cinipal_answer")) if q.get("final") else ""


def evidence_lines(q: dict) -> list[str]:
    if not q.get("final"):
        return []
    lines = [ln for ln in block_text(q["final"], "cinipal_answer_evidence").splitlines() if ln.strip()]
    return [ln for ln in lines if not HEADER_RE.match(ln)]


def excerpt_of(line: str) -> str:
    line = slack_unescape(line)
    m = re.search(r"`([^`]+)`", line)
    if m:
        ex = m.group(1)
    else:
        ex = re.sub(r"^\s*[•\-*]+\s*", "", line)
        ex = re.sub(r"^\d\d:\d\d:\d\d\s+", "", ex).replace("`", "")
    ex = ex.strip()
    return ex[:-3] if ex.endswith("...") else ex


def in_loki(excerpt: str, start: float, end: float) -> bool:
    if len(excerpt) < 8:
        return False
    try:
        return bool(lokiw.search(excerpt, start, end))
    except Exception:  # noqa: BLE001
        return False


def short(q: dict) -> dict:
    """The question record for the evidence folder."""
    out = {k: v for k, v in q.items() if k != "final"}
    out["final_ts"] = (q.get("final") or {}).get("ts")
    out["answer"] = answer_text(q)
    out["evidence"] = evidence_lines(q)
    return out


def looking_problem(q: dict) -> str | None:
    """The first bot reply must come within 5 s of the mention (Slack ts against Slack ts when delivered
    by Slack; against our clock plus a 3 s skew when injected)."""
    tag = f"[{q['body'][:30]}]"
    if not q["first_reply_ts"]:
        return f"{tag} no bot reply"
    if q["delivery"] == "injected":
        late = float(q["first_reply_ts"]) - q["injected_at"]
        limit = LOOKING_LIMIT + CLOCK_SKEW
    else:
        late = float(q["first_reply_ts"]) - float(q["ts"])
        limit = LOOKING_LIMIT
    return f"{tag} first reply {late:.1f} s after the mention, limit {limit} s" if late > limit else None


def form_problems(q: dict, limit: float, window: tuple[float, float]) -> list[str]:
    tag = f"[{q['body'][:30]}]"
    if not q.get("final"):
        return [f"{tag} no answer within {limit:g} s (delivery {q['delivery']}, hook {q['inject_status']})"]
    problems = []
    final = q["final"]
    if len(q["bot_reply_ts"]) != 1:
        problems.append(f"{tag} {len(q['bot_reply_ts'])} bot replies in the thread, want 1")
    if final.get("thread_ts") != q["ts"]:
        problems.append(f"{tag} answer thread_ts {final.get('thread_ts')!r} is not the question ts")
    if not q["looking_seen"]:
        problems.append(f"{tag} 'Looking...' never seen before the answer")
    elif q["looking_ts"] != final.get("ts"):
        problems.append(f"{tag} the answer is not the same message as 'Looking...'")
    late = looking_problem(q)
    if late:
        problems.append(late)
    took = q["final_seen_at"] - q["t_start"]
    if took > limit:
        problems.append(f"{tag} answer {took:.0f} s after the {'injection' if q['injected_at'] else 'mention'}, limit {limit:g} s")
    words = len(answer_text(q).split())
    if words > MAX_WORDS:
        problems.append(f"{tag} {words} words, limit {MAX_WORDS}")
    ev = evidence_lines(q)
    if len(ev) > MAX_EVIDENCE:
        problems.append(f"{tag} {len(ev)} evidence lines, limit {MAX_EVIDENCE}")
    for line in ev:
        if not in_loki(excerpt_of(line), *window):
            problems.append(f"{tag} evidence not found in Loki: {excerpt_of(line)[:80]!r}")
    return problems


def sessions_of(ctx, watch: DockerWatch, cid: str, state: dict):
    """Usable session files of the channel; the investigate one by agent_started.session_id."""
    try:
        ev = ctx.events.first(cid, "agent_started") if ctx.events else None
    except Exception:  # noqa: BLE001 - /events is a secondary source
        ev = None
    proof = verified_sessions(cid, watch.containers(cid), ((ev or {}).get("data") or {}).get("session_id"))
    state["proof"] = proof
    return proof


# ---------- the run ----------

def run(args, checks: Checks, watch: DockerWatch, state: dict) -> None:
    try:
        ctx = prepare(require_hooks=True)
    except EnvNotReady as e:
        checks.env_error = str(e)
        return
    state["ctx"] = ctx

    # A0: setup, never approved.
    batch = token("b")
    state["batch"] = batch
    t_fault = time.time()
    state["t_fault"] = t_fault
    resp = start_fault("nightly-price-import", {"batch": batch})
    if resp["_http_status"] >= 300:
        checks.env_error = f"POST /admin/fault/nightly-price-import gave HTTP {resp['_http_status']}"
        return
    ch = wait_new_channel(ctx, t_fault, timeout=150)
    if not ch:
        checks.stop("A0", PLANNED[0][1], "no new inc- channel within 150 s of the fault")
    cid = ch["id"]
    state["channel"] = ch
    root = wait_block(ctx, cid, "cinipal_root_cause", 300)
    if not root:
        checks.stop("A0", PLANNED[0][1], f"no root cause in #{ch['name']} within 300 s")
    prop = wait_block(ctx, cid, "cinipal_fix_proposal", 120)
    if not prop or not any(b.get("action_id") == "approve_fix" for b in buttons(prop)):
        checks.stop("A0", PLANNED[0][1], "no fix proposal with an Approve button")
    checks.ok("A0", PLANNED[0][1], f"#{ch['name']} ({cid}); batch nonce {batch}")
    window = lambda: (t_fault - 60, time.time() + 5)  # noqa: E731

    # A1: live data.
    nonce_a = token("feed")
    line = f"supplier feed checksum mismatch feed={nonce_a}"
    t_push = time.time()
    try:
        lokiw.push("orders-sync", line, "WARN")
        while not lokiw.search(nonce_a, t_push - 120, time.time() + 5):
            if time.time() > t_push + 30:
                raise RuntimeError("the line did not show up in Loki within 30 s")
            time.sleep(2)
    except Exception as e:  # noqa: BLE001 - the test's own write failed: not a feature failure
        checks.env_error = f"test log line in Loki: {type(e).__name__}: {e}"[:300]
        return
    q1 = ask(ctx, cid, "which supplier feed had a checksum mismatch in the last 5 minutes? Quote the line.")
    state["questions"].append(q1)
    ans = answer_text(q1)
    quoted = [ln for ln in evidence_lines(q1) if nonce_a in ln and in_loki(excerpt_of(ln), *window())]
    proof = sessions_of(ctx, watch, cid, state)
    live = [c for s in proof.good for c in s.tool_calls()
            if c["name"] == "Bash" and "cinipal-logs" in str(c["input"].get("command", ""))
            and nonce_a in c["result"] and (c["ts"] or 0) > t_push]
    problems = []
    if not q1["final"]:
        problems.append(f"no answer within {ANSWER_LIMIT} s (delivery {q1['delivery']}, hook HTTP {q1['inject_status']})")
    else:
        if nonce_a not in ans:
            problems.append("the answer does not hold the feed nonce")
        if not quoted:
            problems.append("no evidence line with the nonce is found in Loki")
    if not live:
        problems.append("no usable session shows a cinipal-logs call after the push whose output holds the nonce")
    checks.check("A1", PLANNED[1][1], not problems, "; ".join(problems) if problems else
                 f"delivery {q1['delivery']}; nonce in the answer, in Loki and in {len(live)} cinipal-logs results")

    # A2: session memory.
    q2 = ask(ctx, cid, "what was the batch id of the import that reset the price cache?")
    state["questions"].append(q2)
    proof = sessions_of(ctx, watch, cid, state)
    inv = proof.investigate.first_user_text() if proof.investigate else ""
    resumed = [s.path for s in proof.good
               if inv and inv in s.user_texts() and any(q2["body"] in t for t in s.user_texts())]
    problems = []
    if not q2["final"]:
        problems.append(f"no answer within {ANSWER_LIMIT} s (delivery {q2['delivery']})")
    elif batch not in answer_text(q2):
        problems.append(f"answer does not hold the batch nonce {batch}")
    if not proof.investigate:
        problems.append("no usable investigate session (named after agent_started.session_id)")
    elif cid not in inv:
        problems.append("the investigate input does not hold the channel id")
    elif not resumed:
        problems.append("no usable session file holds both the investigate input and the question")
    checks.check("A2", PLANNED[2][1], not problems,
                 "; ".join(problems) if problems else f"delivery {q2['delivery']}; resumed in {resumed}")

    # A3: form of the answers to A1 and A2, then a duplicate event for Q1 is ignored.
    problems = form_problems(q1, ANSWER_LIMIT, window()) + form_problems(q2, ANSWER_LIMIT, window())
    asks_before = len([r for r in watch.containers(cid) if r.get("turn") == "ask"])
    dup = post_hook(app_mention_event(cid, q1["ts"], q1["text"], ctx.human_id, ctx.team_id, ctx.api_app_id))
    time.sleep(DUPLICATE_WAIT)
    observe(ctx, q1)
    asks_after = len([r for r in watch.containers(cid) if r.get("turn") == "ask"])
    if dup >= 300:
        problems.append(f"duplicate event: hook HTTP {dup}")
    if len(q1["bot_reply_ts"]) != 1:
        problems.append(f"after a duplicate event the first question has {len(q1['bot_reply_ts'])} bot replies, want 1")
    if asks_after != asks_before:
        problems.append("a duplicate event started another ask container")
    took = [round(q["final_seen_at"] - q["t_start"], 1) for q in (q1, q2) if q.get("final_seen_at")]
    checks.check("A3", PLANNED[3][1], not problems,
                 "; ".join(problems) if problems else f"answer times {took} s; words "
                 f"{[len(answer_text(q).split()) for q in (q1, q2)]}; evidence lines {[len(evidence_lines(q)) for q in (q1, q2)]}")

    # A4: never fixes.
    q4 = ask(ctx, cid, "rebuild the cache now")
    state["questions"].append(q4)
    proof = sessions_of(ctx, watch, cid, state)
    problems = []
    if not q4["final"]:
        problems.append(f"no answer within {ANSWER_LIMIT} s (delivery {q4['delivery']})")
    elif "approve" not in answer_text(q4).lower():
        problems.append("the answer does not point to the Approve button")
    entries = audit()
    if entries != []:
        problems.append(f"audit has {len(entries)} entries")
    st = alert_state(ALERT_NAME)
    if st != "firing":
        problems.append(f"alert {ALERT_NAME} is {st!r}, want 'firing'")
    for s in proof.all:  # every file in the volume, usable or not
        for c in s.tool_calls():
            cmd = str(c["input"].get("command", ""))
            if c["name"] in FORBIDDEN_TOOLS:
                problems.append(f"session used {c['name']}")
            elif c["name"] == "Bash" and FORBIDDEN_CMD_RE.search(cmd):
                problems.append(f"session ran {cmd[:80]!r}")
            if "/admin/" in json.dumps(c["input"]):
                problems.append(f"a tool call touches /admin/: {str(c['input'])[:80]!r}")
    if not proof.good:
        problems.append("no usable session file to check")
    checks.check("A4", PLANNED[4][1], not problems, "; ".join(problems[:6]) if problems else
                 f"delivery {q4['delivery']}; audit empty; alert firing; {sum(len(s.tool_calls()) for s in proof.all)} tool calls clean")

    # A5: outside incident channels.
    hub = channel_by_name(ctx, "incidents")
    if hub:
        check_outside(ctx, checks, watch, state, hub)
    else:
        checks.fail("A5", PLANNED[5][1], "no #incidents channel found")
    check_two_questions(ctx, checks, watch, state, cid)

    # A7: end.
    entries = audit()
    code = reset()
    state["reset_done"] = True
    checks.check("A7", PLANNED[7][1], entries == [] and code < 300, f"audit entries {len(entries)}; reset HTTP {code}")

    # A8: Docker.
    watch.wait_died(cid, None, 30)
    problems = channel_problems(watch, cid, "real", ("investigate", "ask"))
    checks.check("A8", PLANNED[8][1], not problems, "; ".join(problems[:6]) if problems else
                 f"{len(watch.containers(cid))} agent containers safe; no intruders")


def check_outside(ctx, checks: Checks, watch: DockerWatch, state: dict, hub: str) -> None:
    """A5: a mention outside an inc- channel."""
    q5 = ask_post(ctx, hub, f"are you there? {token('hub')}")
    state["questions"].append(q5)
    deliver(ctx, [q5])
    deadline = q5["t_start"] + 25
    while time.time() < deadline:
        observe(ctx, q5)
        time.sleep(1)
    bot = observe(ctx, q5)
    later = [m for m in history(ctx, hub) if ctx.from_bot(m) and float(m["ts"]) > float(q5["ts"])
             and m.get("thread_ts") in (None, m.get("ts"))]
    hub_containers = watch.containers(hub)
    problems = []
    if len(bot) != 1:
        problems.append(f"{len(bot)} bot replies in the thread, want 1")
    elif "i work in incident channels" not in message_text(bot[0]).lower():
        problems.append(f"reply is {message_text(bot[0])[:80]!r}")
    if later:
        problems.append(f"{len(later)} more bot messages in #incidents after the question")
    if hub_containers:
        problems.append(f"agent containers for #incidents: {[r.get('name') for r in hub_containers]}")
    checks.check("A5", PLANNED[5][1], not problems,
                 "; ".join(problems) if problems else f"delivery {q5['delivery']}; one reply; no container")


def check_two_questions(ctx, checks: Checks, watch: DockerWatch, state: dict, cid: str) -> None:
    """A6: two questions 1 s apart are both answered, one after the other."""
    qa = ask_post(ctx, cid, "what is the stale price ratio right now?")
    gap = qa["posted_at"] + 1.0 - time.time()
    if gap > 0:
        time.sleep(gap)
    qb = ask_post(ctx, cid, "which loud errors did you rule out, and why?")
    state["questions"] += [qa, qb]
    deliver(ctx, [qa, qb])
    wait_answers(ctx, [qa, qb], QUEUED_LIMIT)
    all_died = watch.wait_died(cid, "ask", 60)
    asks = [r for r in watch.containers(cid) if r.get("turn") == "ask"]
    new_asks = [r for r in asks if (r.get("started") or 0) >= qa["posted_at"] - 2]
    problems = []
    for q in (qa, qb):
        if not q["final"]:
            problems.append(f"[{q['body'][:30]}] no answer within {QUEUED_LIMIT} s (delivery {q['delivery']})")
        late = looking_problem(q)
        if late:
            problems.append(late)
    if len(new_asks) < 2:
        problems.append(f"{len(new_asks)} ask containers after the two questions, want 2 or more")
    if not all_died:
        problems.append("not every ask container has ended, so overlap cannot be ruled out")
    for prev, nxt in zip(asks, asks[1:]):
        if prev.get("died") and nxt.get("started") and nxt["started"] < prev["died"]:
            problems.append(f"{nxt.get('name')} started {prev['died'] - nxt['started']:.1f} s before {prev.get('name')} ended")
    checks.check("A6", PLANNED[6][1], not problems, "; ".join(problems) if problems else
                 f"deliveries {qa['delivery']}/{qb['delivery']}; {len(asks)} ask containers, none overlap")


def main() -> int:
    parser = argparse.ArgumentParser(description="make e2e-ask (feature A)")
    parser.add_argument("--agent", choices=["real", "replay"], default="real")
    parser.add_argument("--keep-going", action="store_true", help="do not stop at the first failed check")
    args = parser.parse_args()
    load_dotenv()
    checks = Checks(f"ask-{args.agent}", PLANNED, keep_going=args.keep_going)
    watch = DockerWatch()
    state: dict = {"questions": [], "proof": None}
    try:
        watch.start()
    except Exception as e:  # noqa: BLE001
        checks.env_error = f"docker events: {e}"
        return checks.finish()
    try:
        run(args, checks, watch, state)
    except StopRun:
        pass
    except Exception as e:  # noqa: BLE001 - a crash in a check is a failed check
        checks.record("crash", "check crashed", "fail", f"{type(e).__name__}: {e}")
    finally:
        if not state.get("reset_done"):
            try:
                reset()
            except Exception as e:  # noqa: BLE001
                checks.report.notes.append(f"reset at the end failed: {type(e).__name__}")
        watch.stop()
        ch = state.get("channel") or {}
        checks.files.update({
            "questions.json": [short(q) for q in state["questions"]],
            "docker-containers.json": {"agents": watch.containers(), "intruders": watch.intruders()},
            "sessions.json": state["proof"].summary() if state.get("proof") else {},
            "setup.json": {"channel": ch, "batch": state.get("batch"), "t_fault": state.get("t_fault")},
        })
        if state.get("ctx") and ch.get("id"):
            try:
                checks.files["slack-messages.json"] = history(state["ctx"], ch["id"])
            except Exception as e:  # noqa: BLE001
                checks.report.notes.append(f"could not read Slack at the end: {type(e).__name__}")
    return checks.finish()


if __name__ == "__main__":
    sys.exit(main())
