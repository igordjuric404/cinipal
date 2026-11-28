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


def _section(block_id: str, text: str) -> dict:
    return {"type": "section", "block_id": block_id, "text": {"type": "mrkdwn", "text": _cut(text)}}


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


def root_cause_message(result: dict) -> tuple[str, list]:
    rc = result.get("root_cause", {})
    lines = [
        f":mag: *Root cause:* {rc.get('summary', 'n/a')}",
        f"Component: `{rc.get('component', '?')}`, trigger: `{rc.get('trigger_component', '?')}`",
        "",
        "*Evidence*",
    ]
    for ev in result.get("evidence", []):
        if ev.get("kind") == "log":
            lines.append(f"• {_time(ev.get('ts'))} log: `{_cut(str(ev.get('excerpt', '')), 300)}`")
        else:
            lines.append(f"• {_time(ev.get('ts'))} metric: `{ev.get('query', '')}` = {_num(ev.get('value'))}")
    ruled = result.get("ruled_out", [])
    if ruled:
        lines += ["", "*Ruled out*"]
        lines += [f"• `{r.get('component', '?')}`: {r.get('why', '')}" for r in ruled]
    seen = result.get("seen_before") or {}
    if seen.get("count"):
        lines += ["", f"*Seen before:* {seen['count']} times (source: `{seen.get('source', '?')}`)"]
    lines += ["", f"*Confidence:* {result.get('confidence', '?')}"]
    text = "\n".join(lines)
    return f"Root cause: {rc.get('summary', 'n/a')}", [_section("nucipal_root_cause", text)]


def fix_proposal_message(fix: dict, proposal_id: str, decision: str | None = None) -> tuple[str, list]:
    """The fix proposal. `decision` is None (show buttons), or a line like
    'Approved by <@U123>' that replaces the buttons."""
    action, target = fix.get("action", "none"), fix.get("target", "?")
    body = (
        f":wrench: *Proposed fix*\nAction: `{action}`\nTarget: `{target}`\nReason: {fix.get('reason', '')}"
    )
    if not is_allowed_fix(fix):
        body += "\n_This action is not on the allow-list. I will not run it. A person must decide by hand._"
        return f"Proposed fix: {action} on {target}", [_section("nucipal_fix_proposal", body)]
    blocks = [_section("nucipal_fix_proposal_text", body)]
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
    head = ":white_check_mark: *Recovered.*" if result.get("recovered") else ":x: *Not recovered yet.*"
    text = (
        f"{head} {result.get('summary', '')}\n"
        f"Metric `{m.get('query', '?')}`: before {_num(m.get('before'))}, after {_num(m.get('after'))}"
    )
    return text, [_section("nucipal_recovery", text)]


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
