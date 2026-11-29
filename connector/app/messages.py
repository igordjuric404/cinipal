"""Pure functions that build Slack text and blocks. No Slack calls here.

Each builder returns (text, blocks). `text` is the fallback for
notifications; `blocks` is what people see.
"""

import os
import re

ALLOWED_FIXES = {("rebuild_price_cache", "orders-sync")}
MAX_SECTION = 2900  # Slack limit for a section text is 3000 characters.

_TOKEN_RE = re.compile(r"(xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|sk-ant-[A-Za-z0-9_-]+)")
_SECRET_KEYS = ("SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "STANDIN_SLACK_BOT_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")


def redact(text: str) -> str:
    """Remove anything that looks like a token. Use it on every error text."""
    text = str(text)
    for key in _SECRET_KEYS:
        val = os.environ.get(key, "")
        if len(val) > 8:
            text = text.replace(val, "[redacted]")
    return _TOKEN_RE.sub("[redacted]", text)


def _cut(text: str, n: int = MAX_SECTION) -> str:
    return text if len(text) <= n else text[: n - 3] + "..."


def _time(ts) -> str:
    """'2026-11-28T21:16:07.595Z' -> '21:16:07'. Anything else stays as it is."""
    m = re.search(r"T(\d\d:\d\d:\d\d)", str(ts or ""))
    return m.group(1) if m else str(ts or "?")


def _num(value) -> str:
    """0.8974358974358975 -> '0.9'. Not a number: as it is."""
    try:
        return f"{float(value):.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(value)


def _section(block_id: str, text: str, verbatim: bool = False) -> dict:
    """verbatim=True: Slack keeps the text as it is (no auto links), for exact log lines."""
    obj = {"type": "mrkdwn", "text": _cut(text)}
    if verbatim:
        obj["verbatim"] = True
    return {"type": "section", "block_id": block_id, "text": obj}


def is_allowed_fix(fix: dict) -> bool:
    return (fix.get("action"), fix.get("target")) in ALLOWED_FIXES


def ack_message() -> tuple[str, list]:
    text = ":eyes: I am on it. I will read the logs and metrics (read-only) and post what I find."
    return text, [_section("nucipal_ack", text)]


def status_message(line: str) -> tuple[str, list]:
    text = f":hourglass_flowing_sand: {line}"
    return text, [_section("nucipal_status", text)]


def error_message(what: str, detail: str) -> tuple[str, list]:
    text = f":warning: {what}\n```{_cut(redact(detail), 1500)}```\nNo fix was run. Please take over by hand."
    return text, [_section("nucipal_error", text)]


DIVIDER = {"type": "divider"}


def _first_sentence(text: str) -> str:
    text = str(text or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def root_cause_message(result: dict, seen: dict | None = None) -> tuple[str, list]:
    """`seen`: kb.seen_before() of the runbook the agent cites (the count is plain code), or None."""
    rc = result.get("root_cause", {})
    head = [
        ":mag: *Root cause found*",
        rc.get("summary", "n/a"),
        "",
        f"*Component*: `{rc.get('component', '?')}`",
        f"*Trigger*: `{rc.get('trigger_component', '?')}`",
    ]
    if seen and isinstance(seen.get("count"), int):
        word = "time" if seen["count"] == 1 else "times"
        head.append(f"*Seen before*: {seen['count']} {word} (`{seen.get('source', '?')}`)")
    head.append(f"*Confidence*: {str(result.get('confidence', '?')).capitalize()}")
    blocks = [_section("nucipal_root_cause", "\n".join(head))]

    ev_lines = ["*Evidence*"]
    for ev in result.get("evidence", []):
        if ev.get("kind") == "log":
            excerpt = _cut(str(ev.get("excerpt", "")), 300).replace("`", "'")
            ev_lines.append(f"• {_time(ev.get('ts'))}  `{excerpt}`")
        else:
            ev_lines.append(f"• {_time(ev.get('ts'))}  metric `{ev.get('query', '')}` = *{_num(ev.get('value'))}*")
    if len(ev_lines) > 1:
        blocks += [DIVIDER, _section("nucipal_root_cause_evidence", "\n".join(ev_lines))]

    ruled = result.get("ruled_out", [])
    if ruled:
        lines = ["*Ruled out*"] + [f"• `{r.get('component', '?')}`: {_first_sentence(r.get('why', ''))}" for r in ruled]
        blocks += [DIVIDER, _section("nucipal_root_cause_ruled_out", "\n".join(lines))]
    return f"Root cause: {rc.get('summary', 'n/a')}", blocks


def fix_proposal_message(fix: dict, proposal_id: str, decision: str | None = None) -> tuple[str, list]:
    """The fix proposal. `decision` is None (show buttons), or a line like
    'Approved by <@U123>' that replaces the buttons."""
    action, target = fix.get("action", "none"), fix.get("target", "?")
    lines = [
        ":wrench: *Proposed fix*",
        f"*Action*: `{action}`",
        f"*Target*: `{target}`",
        f"*Why*: {fix.get('reason', '')}",
    ]
    if not is_allowed_fix(fix):
        lines.append("_This action is not on the allow-list. I will not run it. A person must decide by hand._")
        return f"Proposed fix: {action} on {target}", [_section("nucipal_fix_proposal", "\n".join(lines))]
    lines.append("*Runs as*: the person who clicks Approve. Nothing runs before that.")
    blocks = [_section("nucipal_fix_proposal_text", "\n".join(lines)), DIVIDER]
    if decision is None:
        blocks.append({
            "type": "actions",
            "block_id": "nucipal_fix_proposal",
            "elements": [
                {"type": "button", "action_id": "approve_fix", "style": "primary",
                 "text": {"type": "plain_text", "text": "Approve"}, "value": proposal_id},
                {"type": "button", "action_id": "deny_fix", "style": "danger",
                 "text": {"type": "plain_text", "text": "Deny"}, "value": proposal_id},
            ],
        })
    else:
        blocks.append(_section("nucipal_fix_proposal", decision))
    return f"Proposed fix: {action} on {target}", blocks


def fix_result_message(fix: dict, http_status: int, approved_by: str) -> tuple[str, list]:
    ok = 200 <= http_status < 300
    icon = ":gear:" if ok else ":warning:"
    text = (f"{icon} Ran `{fix.get('action')}` on `{fix.get('target')}` as <@{approved_by}>. "
            f"HTTP status {http_status}. " + ("Now I check that it recovered." if ok else "The fix call failed."))
    return text, [_section("nucipal_fix_result", text)]


def recovery_message(result: dict) -> tuple[str, list]:
    m = result.get("metric") or {}
    head = ":white_check_mark: *Recovered*" if result.get("recovered") else ":x: *Not recovered yet*"
    metric = (
        f"*Metric*: `{m.get('query', '?')}`\n"
        f"*Before*: {_num(m.get('before'))}\n"
        f"*After*: {_num(m.get('after'))}"
    )
    word = "Recovered" if result.get("recovered") else "Not recovered yet"
    text = f"{word}. Metric {m.get('query', '?')}: before {_num(m.get('before'))}, after {_num(m.get('after'))}"
    return text, [
        _section("nucipal_recovery", f"{head}\n{result.get('summary', '')}"),
        DIVIDER,
        _section("nucipal_recovery_metric", metric),
    ]


# ---------- questions in the channel (feature A) ----------

ASK_MAX_WORDS = 140      # the prompt asks for 120; this is a hard cut
ASK_MAX_EVIDENCE = 3
OUTSIDE_TEXT = "I work in incident channels."


def _slack_escape(text: str) -> str:
    """Slack wants &, < and > escaped in message text."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cut_words(text: str, n: int) -> str:
    """Keep the first n words (and the spacing between them)."""
    words = list(re.finditer(r"\S+", text))
    if len(words) <= n:
        return text
    return text[: words[n - 1].end()] + "..."


def ask_looking_message() -> tuple[str, list]:
    text = "Looking..."
    return text, [_section("nucipal_answer_status", f":mag: {text}")]


def ask_outside_message() -> tuple[str, list]:
    return OUTSIDE_TEXT, [_section("nucipal_answer_outside", OUTSIDE_TEXT)]


def ask_answer_message(result: dict) -> tuple[str, list]:
    """The answer to a question: block `nucipal_answer`, then log lines in `nucipal_answer_evidence`
    (one per line, in backticks), then metric points in `nucipal_answer_metrics`."""
    answer = _cut_words(redact(str(result.get("answer") or "").strip()), ASK_MAX_WORDS) or "I have no answer."
    answer = _slack_escape(answer)
    blocks = [_section("nucipal_answer", answer)]
    evidence = [e for e in result.get("evidence") or [] if isinstance(e, dict)][:ASK_MAX_EVIDENCE]
    logs = [e for e in evidence if e.get("kind") == "log" and str(e.get("excerpt") or "").strip()]
    metrics = [e for e in evidence if e.get("kind") == "metric"]
    if logs:
        lines = ["*Evidence*"]
        for ev in logs:
            excerpt = _slack_escape(_cut(redact(str(ev["excerpt"]).strip()), 300).replace("`", "'"))
            lines.append(f"• {_time(ev.get('ts'))}  `{excerpt}`")
        blocks.append(_section("nucipal_answer_evidence", "\n".join(lines), verbatim=True))
    if metrics:
        lines = [f"• {_time(ev.get('ts'))}  metric `{_slack_escape(redact(str(ev.get('query', ''))).replace('`', "'"))}` = "
                 f"*{_num(ev.get('value'))}*" for ev in metrics]
        blocks.append(_section("nucipal_answer_metrics", "\n".join(lines), verbatim=True))
    return _cut(answer, 300), blocks


def ask_problem_message(text: str) -> tuple[str, list]:
    """A reply in the answer's place when no answer could be made (no session, agent error)."""
    text = f":warning: {redact(text)}"
    return text, [_section("nucipal_answer", _cut(text, 1500))]


def preflight_message() -> tuple[str, list]:
    text = "Preflight check. Click the button once."
    return text, [
        _section("nucipal_preflight_text", text),
        {"type": "actions", "block_id": "nucipal_preflight",
         "elements": [{"type": "button", "action_id": "preflight_click",
                       "text": {"type": "plain_text", "text": "Click"}, "value": "preflight"}]},
    ]


def progress_from_line(obj: dict) -> str | None:
    """Turn one stream-json line into a short progress text, or None.
    Best effort: any unknown shape gives None."""
    try:
        if obj.get("type") != "assistant":
            return None
        for part in obj.get("message", {}).get("content", []):
            if part.get("type") != "tool_use":
                continue
            inp = part.get("input") or {}
            detail = inp.get("command") or inp.get("file_path") or inp.get("pattern") or inp.get("path") or ""
            return _cut(f"Running {part.get('name', 'tool')}: {redact(detail)}", 200)
    except (AttributeError, TypeError):
        return None
    return None
