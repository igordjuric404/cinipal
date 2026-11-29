"""make e2e-runbook / make e2e-runbook-discard: feature B, a runbook at the end of the
incident, approved by a person (docs/night-plan.md section B, docs/test-contract.md).

    python runbook_check.py --agent real            incidents 1 (Edit) and 2 (Approve)
    python runbook_check.py --agent replay --discard incident 3 (Discard, no Claude cost)
    add --keep-going to run on after a failed check

The KB volume is copied to a backup volume at the start and restored at the end, so test
runbooks never reach the demo.

Contract the builder must follow:
- After the `nucipal_recovery` message ("Recovered"), the bot posts ONE draft message, a
  TOP-LEVEL channel message (not a thread reply, not a broadcast): block `runbook_draft` holds the full draft text (at most 3000 characters) with the
  sections Symptoms / How to confirm / Fix / What not to do / Follow-up (headings matched
  case-insensitively at the start of a line, markdown marks allowed). The same message has
  exactly 3 buttons `runbook_approve`, `runbook_edit`, `runbook_discard`, all with the
  same value: the draft id. The agent writes the draft in a turn named `runbook`
  (container `nucipal-agent-<channel id>-runbook[-_.0-9...]`, Cmd holds "runbook"). The
  agent writes it: at most 20% of the draft's text lines may already be in the user text the
  connector gives that turn (no pre-built draft), and 80% must be in the turn's own output.
- Edit: `views.open` with the click's trigger_id; modal callback_id `runbook_edit_modal`,
  private_metadata = draft id, ONE input block `runbook_text` with a multi-line
  `plain_text_input` `runbook_text_input` whose initial_value is the draft. The connector
  logs the view it tried to open in an event of the channel's /events (Slack answers
  invalid_trigger_id to the injected click; that is fine). The test hook accepts
  `view_submission`.
- Save (Approve, or a submitted edit): `runbooks/<runbook_id>.md` in the volume named
  exactly `nucipal-kb`. Line 1:
  `<!-- approved_by: <name> (<user_id>) | approved_at: <ISO-8601> | incident: <channel name> | edited: yes|no -->`
  then the body: exactly the draft shown in Slack (Approve, after Slack's &amp; &lt; &gt;
  are undone) or exactly the submitted text (Edit). When the runbook existed, the old
  version is moved to `runbooks/history/` (same bytes); a new runbook needs no history. A new note
  `incidents/<YYYY-MM-DD>-<runbook_id>-<channel name>.md` starts with front matter that
  holds `runbook: <runbook_id>`. The draft message loses its buttons, and the channel shows
  "Saved to the knowledge base by <@user_id>" in a TOP-LEVEL bot message (or in the draft).
- Discard: nothing in the KB changes; the draft message loses its buttons and the channel
  shows "Discarded. Nothing was saved." in a TOP-LEVEL bot message (or in the draft).
- No KB change without a click. Clicks by bots, a second click, and a submit with an
  unknown draft id save nothing. Every agent container mounts `nucipal-kb` at /kb read-only
  and passes lib/containers.container_problems; no other container mounts the volumes.
- Session files count only when lib/transcript.verified_sessions accepts them.
- "Seen before" in the root cause message is counted by plain code from the KB notes, so
  incident 2 shows incident 1's count + 1.

Exit codes: 0 all passed, 1 a check failed, 2 environment not ready, 3 lock mismatch.

EXPECTED FIRST FAILURE on today's code: B0 FAILS (the volume nucipal-kb does not exist;
the KB is baked into the agent image). B0 does not stop the run. The incident runs, then
B1.2 FAILS and stops the run: no `runbook_draft` message after "Recovered".
With --discard the same: B0 fails, then B3.2 fails.
Mutation: `--agent replay` without --discard must fail B1.4, B1.5 and B1.6 (replay writes
no session file, starts no real runbook turn, and its containers are not in real mode).
"""
import sys

sys.dont_write_bytecode = True

from lib.lock import check_lock  # noqa: E402

check_lock()

import argparse  # noqa: E402
import html  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

from lib import kbvol  # noqa: E402
from lib.config import load_dotenv  # noqa: E402
from lib.containers import channel_problems  # noqa: E402
from lib.dockerwatch import KB_VOLUME, DockerWatch  # noqa: E402
from lib.incident import (Checks, EnvNotReady, StopRun, block_text, firing_alerts, history, inject_click,  # noqa: E402
                          message_by_ts, prepare, reset, seen_before, slack_unescape, start_fault, wait_block,
                          wait_new_channel, wait_resolved)
from lib.inject import post_hook, view_submission  # noqa: E402
from lib.nonce import token  # noqa: E402
from lib.services import get_json, to_epoch  # noqa: E402
from lib.slack import buttons, message_text  # noqa: E402
from lib.transcript import verified_sessions  # noqa: E402

DRAFT_BUTTONS = ["runbook_approve", "runbook_discard", "runbook_edit"]
MAX_DRAFT_CHARS = 3000
SAVE_LIMIT = 15
IDLE_SECONDS = 30
NEGATIVE_WAIT = 10
MAX_PROMPT_SHARE = 0.2   # B1.4: draft lines allowed in the runbook turn's own user text
MIN_OUTPUT_SHARE = 0.8   # B1.4: draft lines that must be in the runbook turn's output
SECTION_PATTERNS = [  # most specific first
    ("How to confirm", r"how\s+to\s+confirm"),
    ("What not to do", r"what\s+not\s+to\s+do"),
    ("Follow-up", r"follow[\s-]?up"),
    ("Symptoms", r"symptoms?"),
    ("Fix", r"fix"),
]
SECTION_RES = [(name, re.compile(r"^[\s*#_>•\-\d.)]*" + pat + r"\b", re.IGNORECASE)) for name, pat in SECTION_PATTERNS]
HEADER_RE = re.compile(r"^<!-- approved_by: (?P<name>.+?) \((?P<uid>[A-Z0-9]+)\) \| approved_at: (?P<at>\S+) "
                       r"\| incident: (?P<inc>\S+) \| edited: (?P<edited>yes|no) -->$")
SAVED_TEXT = "Saved to the knowledge base by <@{uid}>"
DISCARD_TEXT = "Discarded. Nothing was saved."

PLANNED_FULL = [
    ("B0", "KB volume nucipal-kb exists; backup made"),
    ("B1.1", "Incident 1 reaches Recovered (root cause, fix proposal, injected Approve)"),
    ("B1.2", "Draft after Recovered: block runbook_draft, exactly 3 buttons, one draft id"),
    ("B1.3", "Draft at most 3000 characters with the 5 sections"),
    ("B1.4", "Draft text is the runbook turn's own output (80% in its output, at most 20% in its input)"),
    ("B1.5", "'How to confirm' holds a query the agent ran"),
    ("B1.6", "No KB change for 30 s without a click; /kb = nucipal-kb read-only; containers safe, no intruders"),
    ("B1.7", "Edit click: the connector logged the modal with the draft in one multi-line field"),
    ("B1.8", "Edit submit saved within 15 s: header, edited text, history, incident note, Saved message"),
    ("B2.0", "Incident 1 resolved; clean start for incident 2"),
    ("B2.1", "Incident 2 reaches Recovered"),
    ("B2.2", "Seen before = incident 1's count + 1"),
    ("B2.3", "Session file: a Read or Grep output holds the edit nonce"),
    ("B2.4", "Draft 2 after Recovered with 3 buttons"),
    ("B2.5", "A click by a bot user saves nothing; the draft stays open"),
    ("B2.6", "A submit with an unknown draft id saves nothing"),
    ("B2.7", "Approve saved within 15 s: body = the draft in Slack, header, history, incident note, Saved message"),
    ("B2.8", "A second Approve saves nothing"),
    ("B2.9", "Docker: every agent container of both incidents safe and real; no intruders"),
]
PLANNED_DISCARD = [
    ("B0", "KB volume nucipal-kb exists; backup made"),
    ("B3.1", "Incident 3 reaches Recovered (root cause, fix proposal, injected Approve)"),
    ("B3.2", "Draft after Recovered: block runbook_draft, exactly 3 buttons, one draft id"),
    ("B3.3", "Discard: KB unchanged, 'Discarded. Nothing was saved.', buttons gone"),
    ("B3.4", "Docker: every agent container safe (replay mode); no intruders"),
]


# ---------- text helpers ----------

def norm_body(text: str) -> str:
    text = (text or "").replace("\r\n", "\n")
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def norm_words(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"[`*_#>~•]", " ", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text[:-3].rstrip() if text.endswith("...") else text


def top_level(msg: dict) -> bool:
    """A channel message, not a thread reply and not a reply broadcast to the channel."""
    return msg.get("thread_ts") in (None, msg.get("ts"))


def section_of(line: str) -> str | None:
    for name, rx in SECTION_RES:
        if rx.match(line):
            return name
    return None


def sections(draft: str) -> dict[str, str]:
    found: dict[str, list[str]] = {}
    current = None
    for line in draft.splitlines():
        name = section_of(line)
        if name and name not in found:
            current = name
            found[name] = []
        if current:
            found[current].append(line)
    return {k: "\n".join(v) for k, v in found.items()}


def draft_lines(draft: str) -> list[str]:
    """The draft's text lines, normalized; headings and lines under 12 characters left out."""
    out = []
    for line in draft.splitlines():
        n = norm_words(line)
        if len(n) < 12 or (section_of(line) and len(n) <= 20):
            continue
        out.append(n)
    return out


def first_diff(a: str, b: str) -> str:
    la, lb = a.split("\n"), b.split("\n")
    for i, (x, y) in enumerate(zip(la, lb)):
        if x != y:
            return f"line {i + 1}: saved {x[:60]!r} vs want {y[:60]!r}"
    return f"saved {len(la)} lines vs want {len(lb)} lines"


def ran_queries(sessions) -> list[str]:
    """The LogQL / PromQL arguments of every nucipal-logs and nucipal-metrics call."""
    found = []
    for s in sessions:
        for c in s.tool_calls():
            cmd = str(c["input"].get("command", "")) if c["name"] == "Bash" else ""
            for tool in ("nucipal-logs", "nucipal-metrics"):
                if tool not in cmd:
                    continue
                try:
                    tokens = shlex.split(cmd)
                except ValueError:
                    tokens = []
                got = [tokens[i + 1] for i, t in enumerate(tokens[:-1]) if t.split("/")[-1] == tool]
                if not got:
                    got = re.findall(re.escape(tool) + r"\s+'([^']+)'", cmd)
                found += [q for q in got if len(q.strip()) >= 8]
    return found


def walk_json(node):
    """Yield every dict inside a JSON value; strings that hold JSON objects are opened too."""
    if isinstance(node, str) and node.lstrip().startswith("{"):
        try:
            node = json.loads(node)
        except ValueError:
            return
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk_json(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk_json(v)


# ---------- the incident steps ----------

class Run:
    def __init__(self, args, checks: Checks, watch: DockerWatch):
        self.args, self.checks, self.watch = args, checks, watch
        self.ctx = None
        self.backup_name = None
        self.snap0: dict = {}
        self.incidents: list[dict] = []
        self.saved: dict = {}

    def name(self, n: str) -> str:
        return dict(self.checks.planned)[n]

    def proof(self, inc: dict):
        """Usable session files of the incident channel (lib/transcript.verified_sessions)."""
        cid = inc["channel"]["id"]
        try:
            ev = self.ctx.events.first(cid, "agent_started") if self.ctx.events else None
        except Exception:  # noqa: BLE001 - /events is a secondary source
            ev = None
        proof = verified_sessions(cid, self.watch.containers(cid), ((ev or {}).get("data") or {}).get("session_id"))
        inc["proof"] = proof
        return proof

    def want_mode(self) -> str:
        return "replay" if self.args.discard else "real"

    def kb_setup(self) -> None:
        if not kbvol.exists():
            self.checks.fail("B0", self.name("B0"), f"volume {kbvol.VOLUME} does not exist", fatal=False)
            return
        try:
            self.backup_name = kbvol.backup()
            self.snap0 = kbvol.snapshot()
        except Exception as e:  # noqa: BLE001 - without a backup the demo KB is not safe: stop
            raise EnvNotReady(f"KB backup failed: {e}") from None
        self.checks.ok("B0", self.name("B0"), f"{len(self.snap0)} files; backup {self.backup_name}")

    def incident(self, n: str) -> dict:
        ctx = self.ctx
        t_fault = time.time()
        resp = start_fault("nightly-price-import", {"batch": token("b")})
        if resp["_http_status"] >= 300:
            raise EnvNotReady(f"POST /admin/fault/nightly-price-import gave HTTP {resp['_http_status']}")
        ch = wait_new_channel(ctx, t_fault, timeout=150)
        if not ch:
            self.checks.stop(n, self.name(n), "no new inc- channel within 150 s of the fault")
        inc = {"channel": ch, "t_fault": t_fault}
        self.incidents.append(inc)
        cid = ch["id"]
        root = wait_block(ctx, cid, "nucipal_root_cause", 300)
        if not root:
            self.checks.stop(n, self.name(n), f"no root cause in #{ch['name']} within 300 s")
        prop = wait_block(ctx, cid, "nucipal_fix_proposal", 120)
        approve = next((b for b in buttons(prop or {}) if b.get("action_id") == "approve_fix"), None)
        if not approve:
            self.checks.stop(n, self.name(n), "no fix proposal with an Approve button")
        code = inject_click(ctx, cid, prop, "approve_fix", approve.get("value"), channel_name=ch["name"])
        if code >= 300:
            self.checks.stop(n, self.name(n), f"injected Approve: hook HTTP {code}")
        rec = wait_block(ctx, cid, "nucipal_recovery", 240, after_ts=float(prop["ts"]))
        text = message_text(rec or {})
        if not rec or "Recovered" not in text or "Not recovered" in text:
            self.checks.stop(n, self.name(n), "no 'Recovered' message within 240 s of the Approve")
        inc.update(root=root, prop=prop, recovery=rec, seen=seen_before(root))
        self.checks.ok(n, self.name(n), f"#{ch['name']} ({cid}); seen before {inc['seen']}")
        return inc

    def draft(self, n: str, inc: dict) -> dict:
        cid = inc["channel"]["id"]
        msg = wait_block(self.ctx, cid, "runbook_draft", 240, after_ts=float(inc["recovery"]["ts"]))
        if not msg:
            self.checks.stop(n, self.name(n), "no runbook_draft message within 240 s after Recovered")
        btns = buttons(msg)
        ids = sorted(b.get("action_id") for b in btns)
        values = {b.get("value") for b in btns}
        raw = block_text(msg, "runbook_draft")
        if ids != DRAFT_BUTTONS:
            self.checks.stop(n, self.name(n), f"buttons are {ids}, want exactly {DRAFT_BUTTONS}")
        if len(values) != 1 or not next(iter(values)):
            self.checks.stop(n, self.name(n), f"button values differ or are empty: {values}")
        if not raw.strip():
            self.checks.stop(n, self.name(n), "block runbook_draft has no text")
        if not top_level(msg):
            self.checks.stop(n, self.name(n), f"the draft is a thread reply (thread_ts {msg.get('thread_ts')}), want a channel message")
        draft = {"msg": msg, "id": next(iter(values)), "raw": raw, "text": slack_unescape(raw)}
        inc["draft"] = draft
        self.checks.ok(n, self.name(n), f"draft id {draft['id']}; {len(raw)} characters")
        return draft

    def draft_buttons(self, cid: str, ts: str) -> list[str]:
        msg = message_by_ts(self.ctx, cid, ts) or {}
        return sorted(b.get("action_id") for b in buttons(msg) if str(b.get("action_id", "")).startswith("runbook_"))

    def slack_state(self, cid: str, draft_ts: str, text: str) -> tuple[list[str], bool]:
        """One history read: the runbook buttons left on the draft, and whether a bot message
        (the draft itself or a later one) holds `text`."""
        try:
            msgs = history(self.ctx, cid)
        except Exception:  # noqa: BLE001 - the caller polls again
            return ["?"], False
        msg = next((m for m in msgs if m.get("ts") == draft_ts), {})
        btns = sorted(b.get("action_id") for b in buttons(msg) if str(b.get("action_id", "")).startswith("runbook_"))
        said = any(self.ctx.from_bot(m) and top_level(m) and text in message_text(m) and float(m["ts"]) >= float(draft_ts)
                   for m in msgs)
        return btns, said

    def kb_unchanged(self, before: dict, seconds: float) -> tuple[bool, dict]:
        time.sleep(seconds)
        after = kbvol.snapshot()
        d = kbvol.diff(before, after)
        return not any(d.values()), d

    def check_saved(self, inc: dict, t_action: float, before: dict, want_body: str, edited: str) -> list[str]:
        """Wait up to 15 s for the save, then check the file, the history, the note and Slack."""
        cid, chname = inc["channel"]["id"], inc["channel"]["name"]
        draft = inc["draft"]
        saved_text = SAVED_TEXT.format(uid=self.ctx.human_id)
        d, rb, notes, btns, said = {}, [], [], ["?"], False
        while True:
            after = kbvol.snapshot()
            d = kbvol.diff(before, after)
            rb = [p for p in d["added"] + d["changed"]
                  if p.startswith("runbooks/") and not p.startswith("runbooks/history/") and p.endswith(".md")]
            notes = [p for p in d["added"] if p.startswith("incidents/")]
            btns, said = self.slack_state(cid, draft["msg"]["ts"], saved_text)
            if (rb and notes and not btns and said) or time.time() > t_action + SAVE_LIMIT:
                break
            time.sleep(1)
        self.saved.setdefault(chname, {}).update(diff=d, checked_after_s=round(time.time() - t_action, 1))
        problems = []
        if len(rb) != 1:
            return problems + [f"{len(rb)} runbook files changed, want 1 (diff {d})"]
        path = rb[0]
        rid = path[len("runbooks/"):-len(".md")]
        content = kbvol.read(path)
        self.saved[chname].update(path=path, content=content)
        self.saved[chname]["kind"] = "update" if path in before else "new"
        if path in before:  # an update: the old bytes must be kept in runbooks/history/
            old = before[path]
            hist = [p for p in d["added"] if p.startswith("runbooks/history/") and after.get(p) == old]
            if not hist:
                problems.append(f"the old {path} is not in runbooks/history/ (same bytes)")
        first, _, body = content.partition("\n")
        m = HEADER_RE.match(first.strip())
        if not m:
            problems.append(f"line 1 is not the approval header: {first[:120]!r}")
        else:
            at = to_epoch(m["at"])
            if m["uid"] != self.ctx.human_id:
                problems.append(f"approved_by user {m['uid']}, want {self.ctx.human_id}")
            if m["inc"] != chname:
                problems.append(f"incident {m['inc']!r}, want {chname!r}")
            if m["edited"] != edited:
                problems.append(f"edited: {m['edited']}, want {edited}")
            if not at or not (t_action - 5 <= at <= time.time() + 5):
                problems.append(f"approved_at {m['at']!r} is not in the run window")
        if norm_body(body) != norm_body(want_body):
            problems.append(f"body differs from the expected text ({first_diff(norm_body(body), norm_body(want_body))})")
        note_re = re.compile(rf"^incidents/(\d{{4}}-\d{{2}}-\d{{2}})-{re.escape(rid)}-{re.escape(chname)}\.md$")
        good_notes = [p for p in notes if note_re.match(p)]
        if len(good_notes) != 1:
            problems.append(f"new incident notes {notes}, want one incidents/<date>-{rid}-{chname}.md")
        else:
            day = datetime.strptime(note_re.match(good_notes[0]).group(1), "%Y-%m-%d").date()
            today = datetime.now(timezone.utc).date()
            if abs((day - today).days) > 1:
                problems.append(f"incident note date {day} is not today")
            note = kbvol.read(good_notes[0])
            self.saved[chname]["note"] = {"path": good_notes[0], "content": note}
            lines = note.splitlines()
            front = []
            if lines and lines[0].strip() == "---":
                for line in lines[1:]:
                    if line.strip() == "---":
                        break
                    front.append(line.strip())
            if not any(re.fullmatch(rf"runbook:\s*[\"']?{re.escape(rid)}[\"']?", f) for f in front):
                problems.append(f"the note front matter has no 'runbook: {rid}'")
        if btns:
            problems.append(f"draft buttons still there: {btns}")
        if not said:
            problems.append(f"no bot message '{saved_text}'")
        inc["runbook_id"] = rid
        return problems

    # ---------- the parts ----------

    def part_edit(self) -> dict:
        ctx, checks = self.ctx, self.checks
        inc = self.incident("B1.1")
        cid, chname = inc["channel"]["id"], inc["channel"]["name"]
        draft = self.draft("B1.2", inc)
        text = draft["text"]

        heads = sections(text)
        missing = [name for name, _ in SECTION_PATTERNS if name not in heads]
        checks.check("B1.3", self.name("B1.3"), len(draft["raw"]) <= MAX_DRAFT_CHARS and not missing,
                     f"{len(draft['raw'])} characters (limit {MAX_DRAFT_CHARS}); missing sections {missing}")

        self.watch.wait_died(cid, "runbook", 30)
        proof = self.proof(inc)
        sessions = proof.good
        rb = [r for r in self.watch.containers(cid) if r.get("turn") == "runbook"]
        problems = []
        if not rb:
            problems.append("Docker saw no runbook container for this channel")
        problems += [f"{r.get('name')}: AGENT_MODE={r.get('agent_mode')!r}" for r in rb if r.get("agent_mode") != "real"]
        since = (min(r.get("started") or 0 for r in rb) - 1) if rb else float(inc["recovery"]["ts"]) - 10
        corpus = " | ".join(norm_words(s) for sess in sessions for s in sess.assistant_strings(since))
        prompt = " | ".join(norm_words(t) for sess in sessions for t in sess.user_texts(since))
        content = draft_lines(text)
        matched = [ln for ln in content if ln in corpus]
        handed = [ln for ln in content if ln in prompt]
        if not sessions:
            problems.append("no usable Claude session file for this channel")
        elif not prompt:
            problems.append("no user text of the runbook turn in the session files")
        else:
            if len(content) < 3 or len(matched) < MIN_OUTPUT_SHARE * len(content):
                problems.append(f"{len(matched)} of {len(content)} draft lines found in the runbook turn output (want 80%)")
            if len(handed) > MAX_PROMPT_SHARE * len(content):
                problems.append(f"{len(handed)} of {len(content)} draft lines are already in the runbook turn's input "
                                f"(limit 20%): the connector handed the agent a draft")
        checks.check("B1.4", self.name("B1.4"), not problems,
                     "; ".join(problems) if problems else f"{len(matched)} of {len(content)} draft lines in the output, "
                     f"{len(handed)} in the input")

        confirm = re.sub(r"\s+", " ", slack_unescape(heads.get("How to confirm", "")).replace("`", ""))
        queries = ran_queries(sessions)
        used = [q for q in queries if re.sub(r"\s+", " ", q).strip() in confirm]
        checks.check("B1.5", self.name("B1.5"), bool(used),
                     f"{len(used)} of {len(queries)} queries the agent ran are in 'How to confirm'"
                     + ("" if heads.get("How to confirm") else "; no 'How to confirm' section"))

        same, d = self.kb_unchanged(self.snap0, IDLE_SECONDS)
        bad = []
        for r in self.watch.containers(cid):
            kb = [m for m in r.get("mounts") or [] if m.get("dest", "").rstrip("/") == "/kb"]
            if not kb:
                bad.append(f"{r.get('name')}: no /kb mount")
            elif any(m.get("rw") for m in kb):
                bad.append(f"{r.get('name')}: /kb is read-write")
            elif not all(m.get("type") == "volume" and m.get("name") == KB_VOLUME for m in kb):
                bad.append(f"{r.get('name')}: /kb is not the volume {KB_VOLUME}")
        bad += channel_problems(self.watch, cid, "real", ("investigate", "verify", "runbook"))
        problems = ([] if same else [f"KB changed without a click: {d}"]) + bad
        if not self.snap0:
            problems.append("no KB snapshot (volume missing)")
        checks.check("B1.6", self.name("B1.6"), not problems, "; ".join(problems) if problems else
                     f"KB unchanged for {IDLE_SECONDS} s; /kb read-only in {len(self.watch.containers(cid))} containers")

        # Edit click: the modal view in the connector's event log.
        t_click = time.time()
        code = inject_click(ctx, cid, draft["msg"], "runbook_edit", draft["id"], channel_name=chname)
        found, why = None, f"hook HTTP {code}"
        while code < 300 and time.time() < t_click + SAVE_LIMIT and not found:
            events = []
            try:
                events = ctx.events.fetch(cid)
                events = events + [e for e in get_json(ctx.urls["connector"] + "/events")
                                   if (to_epoch(e.get("ts")) or 0) >= t_click - 5]
            except Exception:  # noqa: BLE001 - retried until the limit
                pass
            for node in walk_json(events):
                if node.get("type") != "modal" or not isinstance(node.get("blocks"), list):
                    continue
                inputs = [b for b in node["blocks"] if isinstance(b, dict) and (b.get("element") or {}).get("type") == "plain_text_input"]
                el = (inputs[0].get("element") or {}) if len(inputs) == 1 else {}
                checks_ok = (node.get("callback_id") == "runbook_edit_modal" and node.get("private_metadata") == draft["id"]
                             and len(inputs) == 1 and inputs[0].get("block_id") == "runbook_text"
                             and el.get("action_id") == "runbook_text_input" and el.get("multiline") is True
                             and norm_body(el.get("initial_value", "")) == norm_body(text))
                if checks_ok:
                    found = node
                    break
                why = (f"modal seen but not right: callback {node.get('callback_id')!r}, metadata ok "
                       f"{node.get('private_metadata') == draft['id']}, {len(inputs)} text inputs, initial_value is the draft "
                       f"{norm_body(el.get('initial_value', '')) == norm_body(text)}")
            if not found:
                time.sleep(2)
        checks.check("B1.7", self.name("B1.7"), bool(found), "modal logged with the draft" if found else
                     f"no runbook_edit_modal view in the event log: {why}")

        # Edit submit.
        nonce_e = token("edit")
        inc["nonce_e"] = nonce_e
        edited = text + "\nEdited note: " + nonce_e
        before = kbvol.snapshot()
        t_submit = time.time()
        payload = view_submission("runbook_edit_modal", draft["id"],
                                  {"runbook_text": {"runbook_text_input": {"type": "plain_text_input", "value": edited}}},
                                  ctx.human_id, ctx.human_name, ctx.team_id)
        code = post_hook(payload)
        problems = [f"hook HTTP {code}"] if code >= 300 else self.check_saved(inc, t_submit, before, edited, "yes")
        if not problems and nonce_e not in self.saved[chname].get("content", ""):
            problems.append("the saved runbook does not hold the edit nonce")
        checks.check("B1.8", self.name("B1.8"), not problems,
                     "; ".join(problems) if problems else f"saved {self.saved[chname]['path']} with {nonce_e}")
        return inc

    def between(self, inc1: dict) -> None:
        cid = inc1["channel"]["id"]
        if not wait_resolved(self.ctx, cid, 120):
            self.checks.stop("B2.0", self.name("B2.0"), "the stand-in did not resolve incident 1 within 120 s")
        code = reset()
        deadline, firing = time.time() + 120, ["?"]
        while time.time() < deadline:
            try:
                firing = firing_alerts(self.ctx.urls["grafana"])
            except Exception as e:  # noqa: BLE001
                firing = [f"(rules read failed: {type(e).__name__})"]
            if not firing:
                break
            time.sleep(3)
        if code >= 300 or firing:
            self.checks.stop("B2.0", self.name("B2.0"), f"reset HTTP {code}; firing {firing}")
        self.checks.ok("B2.0", self.name("B2.0"), "incident 1 resolved; reset; no alert firing")

    def part_approve(self, inc1: dict) -> None:
        ctx, checks = self.ctx, self.checks
        inc = self.incident("B2.1")
        cid, chname = inc["channel"]["id"], inc["channel"]["name"]
        c1, c2 = inc1.get("seen"), inc.get("seen")
        checks.check("B2.2", self.name("B2.2"), c1 is not None and c2 == c1 + 1,
                     f"seen before: incident 1 {c1}, incident 2 {c2}")

        sessions = self.proof(inc).good
        nonce_e = inc1.get("nonce_e") or "-"
        hits = [c for s in sessions for c in s.tool_calls() if c["name"] in ("Read", "Grep") and nonce_e in c["result"]]
        checks.check("B2.3", self.name("B2.3"), bool(hits),
                     f"{len(hits)} Read/Grep calls with {nonce_e} in their output; {len(sessions)} session files")

        draft = self.draft("B2.4", inc)

        # A click by a bot user, while the draft is open.
        before = kbvol.snapshot()
        code = inject_click(ctx, cid, draft["msg"], "runbook_approve", draft["id"],
                            user_id=ctx.standin_user_id, user_name=ctx.standin_name, channel_name=chname)
        same, d = self.kb_unchanged(before, NEGATIVE_WAIT)
        btns = self.draft_buttons(cid, draft["msg"]["ts"])
        checks.check("B2.5", self.name("B2.5"), code < 300 and same and btns == DRAFT_BUTTONS,
                     f"hook HTTP {code}; KB diff {d if not same else 'none'}; buttons {btns}")

        # A submit with an unknown draft id.
        before = kbvol.snapshot()
        bogus = "draft-" + token("x")
        payload = view_submission("runbook_edit_modal", bogus,
                                  {"runbook_text": {"runbook_text_input": {"type": "plain_text_input",
                                                                           "value": draft["text"] + "\nEdited note: " + token("x")}}},
                                  ctx.human_id, ctx.human_name, ctx.team_id)
        code = post_hook(payload)
        same, d = self.kb_unchanged(before, NEGATIVE_WAIT)
        checks.check("B2.6", self.name("B2.6"), code < 300 and same, f"hook HTTP {code}; KB diff {d if not same else 'none'}")

        # The real Approve.
        before = kbvol.snapshot()
        t_click = time.time()
        code = inject_click(ctx, cid, draft["msg"], "runbook_approve", draft["id"], channel_name=chname)
        problems = [f"hook HTTP {code}"] if code >= 300 else self.check_saved(inc, t_click, before, draft["text"], "no")
        checks.check("B2.7", self.name("B2.7"), not problems,
                     "; ".join(problems) if problems else f"saved {self.saved[chname]['path']}")

        # A second Approve.
        before = kbvol.snapshot()
        code = inject_click(ctx, cid, draft["msg"], "runbook_approve", draft["id"], channel_name=chname)
        same, d = self.kb_unchanged(before, NEGATIVE_WAIT)
        checks.check("B2.8", self.name("B2.8"), code < 300 and same, f"hook HTTP {code}; KB diff {d if not same else 'none'}")

        # Docker, both incidents.
        self.watch.wait_died(cid, None, 30)
        problems = (channel_problems(self.watch, inc1["channel"]["id"], "real", ("investigate", "verify", "runbook"))
                    + channel_problems(self.watch, cid, "real", ("investigate", "verify", "runbook")))
        checks.check("B2.9", self.name("B2.9"), not problems, "; ".join(problems[:6]) if problems else
                     f"{len(self.watch.containers(inc1['channel']['id'])) + len(self.watch.containers(cid))} agent containers safe")

    def part_discard(self) -> None:
        ctx, checks = self.ctx, self.checks
        inc = self.incident("B3.1")
        cid, chname = inc["channel"]["id"], inc["channel"]["name"]
        draft = self.draft("B3.2", inc)
        before = kbvol.snapshot()
        t_click = time.time()
        code = inject_click(ctx, cid, draft["msg"], "runbook_discard", draft["id"], channel_name=chname)
        btns, said = ["?"], False
        while code < 300 and time.time() < t_click + SAVE_LIMIT:
            btns, said = self.slack_state(cid, draft["msg"]["ts"], DISCARD_TEXT)
            if not btns and said:
                break
            time.sleep(1)
        same, d = self.kb_unchanged(before, max(0.0, t_click + SAVE_LIMIT - time.time()))
        same0 = not any(kbvol.diff(self.snap0, kbvol.snapshot()).values()) if self.snap0 else False
        problems = []
        if code >= 300:
            problems.append(f"hook HTTP {code}")
        if not same or not same0:
            problems.append(f"KB changed: {d}" if not same else "KB differs from the start")
        if btns:
            problems.append(f"draft buttons still there: {btns}")
        if not said:
            problems.append(f"no bot message '{DISCARD_TEXT}'")
        checks.check("B3.3", self.name("B3.3"), not problems, "; ".join(problems) if problems else "nothing saved")

        self.watch.wait_died(cid, None, 30)
        problems = channel_problems(self.watch, cid, self.want_mode(), ("investigate", "verify", "runbook"))
        checks.check("B3.4", self.name("B3.4"), not problems, "; ".join(problems[:6]) if problems else
                     f"{len(self.watch.containers(cid))} agent containers safe")


def main() -> int:
    parser = argparse.ArgumentParser(description="make e2e-runbook (feature B)")
    parser.add_argument("--agent", choices=["real", "replay"], default="real")
    parser.add_argument("--discard", action="store_true", help="incident 3 only (Discard); use with --agent replay")
    parser.add_argument("--keep-going", action="store_true", help="do not stop at the first failed check")
    args = parser.parse_args()
    load_dotenv()
    planned = PLANNED_DISCARD if args.discard else PLANNED_FULL
    checks = Checks(f"runbook-{'discard-' if args.discard else ''}{args.agent}", planned, keep_going=args.keep_going)
    watch = DockerWatch()
    run = Run(args, checks, watch)
    try:
        watch.start()
    except Exception as e:  # noqa: BLE001
        checks.env_error = f"docker events: {e}"
        return checks.finish()
    try:
        run.ctx = prepare(require_hooks=True)
        run.kb_setup()
        if args.discard:
            run.part_discard()
        else:
            inc1 = run.part_edit()
            run.between(inc1)
            run.part_approve(inc1)
    except EnvNotReady as e:
        checks.env_error = str(e)
    except StopRun:
        pass
    except Exception as e:  # noqa: BLE001 - a crash in a check is a failed check
        checks.record("crash", "check crashed", "fail", f"{type(e).__name__}: {e}")
    finally:
        try:
            reset()
        except Exception as e:  # noqa: BLE001
            checks.report.notes.append(f"reset at the end failed: {type(e).__name__}")
        if run.backup_name:
            try:
                kbvol.restore(run.backup_name)
                kbvol.remove(run.backup_name)
                checks.report.notes.append(f"KB restored from {run.backup_name}")
            except Exception as e:  # noqa: BLE001
                msg = f"KB RESTORE FAILED, backup volume {run.backup_name} kept: {type(e).__name__}: {e}"
                print(msg, flush=True)
                checks.report.notes.append(msg)
        watch.stop()
        incs = []
        for inc in run.incidents:
            item = {k: v for k, v in inc.items() if k not in ("proof", "draft")}
            item["draft"] = {k: v for k, v in (inc.get("draft") or {}).items() if k != "msg"}
            item["sessions"] = inc["proof"].summary() if inc.get("proof") else {}
            if run.ctx:
                try:
                    item["slack_messages"] = history(run.ctx, inc["channel"]["id"])
                except Exception as e:  # noqa: BLE001
                    item["slack_messages_error"] = type(e).__name__
            incs.append(item)
        checks.files.update({
            "incidents.json": incs,
            "kb-saved.json": run.saved,
            "kb-start-snapshot.json": run.snap0,
            "docker-containers.json": {"agents": watch.containers(), "intruders": watch.intruders()},
        })
    return checks.finish()


if __name__ == "__main__":
    sys.exit(main())
