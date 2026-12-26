"""Pure functions that build Slack text and blocks. No Slack calls here.

Each builder returns (text, blocks). `text` is the fallback for
notifications; `blocks` is what people see.
"""

import base64
import json
import os
import re

from tools.registry import demo_fix_action_view

MAX_SECTION = 2900  # Slack limit for a section text is 3000 characters.
MAX_MESSAGE_BLOCKS = 50

# The fixed list of fix actions, generated as a view of the canonical demo tool
# records in tools.registry. The agent only picks a name and a parameter value;
# this table decides what an Approve click runs:
#   POST <ORDERS_SYNC_URL>/admin/fix/<path> with the JSON body {<param>: <value>} (or {}).
# `service` is the service the action changes (the demo container serves both).
# An action that is not in this table (for example `none` or `restart_service`) gets
# no buttons: a person must decide.
FIX_ACTIONS = demo_fix_action_view()
PARAM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")  # whole value only: use fullmatch
CONNECT_ACTION = "connect_integration"
CONTROL_PUBLIC_URL = (os.environ.get("CINIPAL_PUBLIC_URL") or "http://localhost:3100").rstrip("/")
INTEGRATIONS_URL = f"{CONTROL_PUBLIC_URL}/integrations"

# The link to the provisioned Grafana dashboard (demo/grafana/dashboards/) in the root cause message.
GRAFANA_PUBLIC_URL = (os.environ.get("GRAFANA_PUBLIC_URL") or "http://localhost:3000").rstrip("/")
DASHBOARD_PATH = "/d/acme-overview"

_TOKEN_RE = re.compile(
    r"(xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|sk-ant-[A-Za-z0-9_-]+"
    r"|sk-proj-[A-Za-z0-9_-]+|sk-svcacct-[A-Za-z0-9_-]+|sk-[A-Za-z0-9]{20,}"
    r"|key_[A-Za-z0-9_-]{16,}|crsr_[A-Za-z0-9_-]{16,}"
    r"|eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,})"
)
_SECRET_KEYS = (
    "SLACK_BOT_TOKEN",
    "SLACK_APP_TOKEN",
    "STANDIN_SLACK_BOT_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CURSOR_API_KEY",
    "OPENAI_API_KEY",
    "CODEX_AUTH_TOKEN",
    "CODEX_API_KEY",
    "CINIPAL_CONNECTOR_SERVICE_KEY",
    "E2E_TEST_TOKEN",
)


def redact(text: str) -> str:
    """Remove anything that looks like a token. Use it on every error text.

    Also removes each secret of _SECRET_KEYS in another form: reversed, hex, base64 and
    base64url (also inside a longer encoded text, and split by line breaks), and any run of
    at least _WINDOW characters of such a form (a part of a token)."""
    text = str(text)
    exact, windows = _secret_forms()
    for form in exact:
        text = text.replace(form, "[redacted]")
    text = _TOKEN_RE.sub("[redacted]", text)
    return _scrub_windows(text, windows) if windows else text


def redact_all(obj):
    """redact() on every string in a Slack message (its text and its blocks)."""
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, (list, tuple)):
        return type(obj)(redact_all(x) for x in obj)
    if isinstance(obj, dict):
        return {k: redact_all(v) for k, v in obj.items()}
    return obj


_WINDOW = 16  # this many characters in a row of a secret form count as a leak
_FORMS_CACHE: tuple = (None, (), frozenset())


def _forms_of(val: str) -> list[str]:
    """The secret, reversed, as hex, and as base64 / base64url at each of the 3 byte offsets it
    can have inside a longer encoded text. Of an encoded form only the part that depends on the
    secret alone is kept (not the first group at an offset, not a last partial group)."""
    raw = val.encode()
    forms = [val, val[::-1], raw.hex(), raw.hex().upper()]
    for k in range(3):
        enc = base64.b64encode(b"\0" * k + raw).decode()
        stable = enc[(4 if k else 0): 4 * ((k + len(raw)) // 3)]
        forms += [stable, stable.replace("+", "-").replace("/", "_")]
    return forms


def _secret_forms() -> tuple[tuple, frozenset]:
    """(exact forms, set of _WINDOW-long runs) for the secrets in the environment. Cached."""
    global _FORMS_CACHE
    vals = tuple(os.environ.get(k, "") for k in _SECRET_KEYS)
    if _FORMS_CACHE[0] == vals:
        return _FORMS_CACHE[1], _FORMS_CACHE[2]
    exact, windows = set(), set()
    for val in vals:
        if len(val) <= 8:
            continue
        for form in _forms_of(val):
            if len(form) >= _WINDOW:
                windows.update(form[i:i + _WINDOW] for i in range(len(form) - _WINDOW + 1))
            elif len(form) >= 8 or form == val:
                exact.add(form)
    exact_t = tuple(sorted(exact, key=len, reverse=True))
    _FORMS_CACHE = (vals, exact_t, frozenset(windows))
    return exact_t, _FORMS_CACHE[2]


def _scrub_windows(text: str, windows: frozenset) -> str:
    """Replace each stretch of `text` that holds a known run (whitespace inside ignored)."""
    keep = [i for i, c in enumerate(text) if not c.isspace()]
    if len(keep) < _WINDOW:
        return text
    squeezed = "".join(text[i] for i in keep)
    hit = bytearray(len(text))
    for j in range(len(squeezed) - _WINDOW + 1):
        if squeezed[j:j + _WINDOW] in windows:
            a, b = keep[j], keep[j + _WINDOW - 1]
            hit[a:b + 1] = b"\x01" * (b + 1 - a)
    if not any(hit):
        return text
    out, i = [], 0
    while i < len(text):
        if hit[i]:
            while i < len(text) and hit[i]:
                i += 1
            out.append("[redacted]")
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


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


def fix_plan(fix: dict) -> dict:
    """What an Approve click would run, from FIX_ACTIONS only.

    Returns {"runnable", "action", "path", "service", "param", "params", "why_not"}.
    `params` holds only the action's own parameter (or nothing). Any other parameter
    the agent gave is dropped. A missing or malformed value makes the plan not runnable."""
    action = str(fix.get("action") or "none")
    spec = FIX_ACTIONS.get(action)
    plan = {"runnable": False, "action": action, "path": None, "service": None, "param": None,
            "params": {}, "why_not": None}
    if spec is None:
        plan["why_not"] = ("No action on the fix list fits." if action == "none"
                           else f"`{action}` is not on the fix list.")
        return plan
    plan.update(path=spec["path"], service=spec["service"], param=spec["param"])
    if spec["param"]:
        given = fix.get("params") if isinstance(fix.get("params"), dict) else {}
        value = given.get(spec["param"])
        if not isinstance(value, str) or not PARAM_RE.fullmatch(value):
            plan["why_not"] = f"The proposal has no valid `{spec['param']}` value."
            return plan
        plan["params"] = {spec["param"]: value}
    plan["runnable"] = True
    return plan


def _param_text(plan: dict) -> str:
    """'`pool` = `orders-writer-12`', or '' for an action without a parameter."""
    if not plan.get("params"):
        return ""
    return ", ".join(f"`{k}` = `{v}`" for k, v in plan["params"].items())


def ack_message() -> tuple[str, list]:
    text = ":eyes: I am on it. I will read the logs and metrics (read-only) and post what I find."
    return text, [_section("cinipal_ack", text)]


SETTING_PROACTIVE_ACTION = "setting_proactive"
SETTING_PIN_ACTION = "setting_pin"

TRIAGE_ESCALATE_ACTION = "escalate_investigation"
TRIAGE_BLOCK_ID = "cinipal_triage"
TRIAGE_VERDICT_LABELS = {
    "address_now": "Address Now",
    "address_soon": "Address Soon",
    "alert_needs_update": "Alert Needs Update",
}

REINVESTIGATE_ACTION = "reinvestigate"
REINVESTIGATE_BLOCK_ID = "cinipal_reinvestigate"
FEEDBACK_UP_ACTION = "feedback_up"
FEEDBACK_DOWN_ACTION = "feedback_down"
FEEDBACK_BLOCK_ID = "cinipal_feedback"
FEEDBACK_MODAL_CALLBACK = "feedback_modal"
FEEDBACK_DESC_BLOCK = "feedback_description_block"
FEEDBACK_DESC_ACTION = "feedback_description"
CONFIRM_ROOT_CAUSE_ACTION = "confirm_root_cause"
CONFIDENCE_EXPLANATION = "Confidence reflects how complete the data is, not certainty."


def feedback_value(investigation_id: str | None = None, session_id: str | None = None) -> str:
    """Encode investigation and session identifiers for feedback button values."""
    return json.dumps(
        {
            "investigation_id": str(investigation_id or ""),
            "session_id": str(session_id or ""),
        },
        separators=(",", ":"),
    )


def parse_feedback_value(value: str | None) -> tuple[str, str | None]:
    """Decode (investigation_id, session_id) from a feedback button value or modal metadata."""
    raw = str(value or "").strip()
    if not raw:
        return "", None
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            return "", None
        if isinstance(data, dict):
            inv_id = str(data.get("investigation_id") or "").strip()
            sess_id = str(data.get("session_id") or "").strip() or None
            return inv_id, sess_id
        return "", None
    return raw, None


def feedback_actions_block(
    investigation_id: str | None = None,
    session_id: str | None = None,
) -> dict:
    """Slack actions block with thumbs up and thumbs down feedback buttons."""
    val = feedback_value(investigation_id, session_id)
    return {
        "type": "actions",
        "block_id": FEEDBACK_BLOCK_ID,
        "elements": [
            {
                "type": "button",
                "action_id": FEEDBACK_UP_ACTION,
                "text": {"type": "plain_text", "text": ":+1: Thumbs up", "emoji": True},
                "value": val,
            },
            {
                "type": "button",
                "action_id": FEEDBACK_DOWN_ACTION,
                "text": {"type": "plain_text", "text": ":-1: Thumbs down", "emoji": True},
                "value": val,
            },
        ],
    }


def reinvestigate_block(investigation_id: str) -> dict:
    return {
        "type": "actions",
        "block_id": REINVESTIGATE_BLOCK_ID,
        "elements": [{
            "type": "button",
            "action_id": REINVESTIGATE_ACTION,
            "text": {"type": "plain_text", "text": "Reinvestigate"},
            "value": investigation_id,
        }],
    }


def _triage_impact_text(value) -> str:
    if isinstance(value, dict):
        return str(value.get("description") or "Impact unknown.")
    return str(value or "Impact unknown.")


def _triage_fix_line(fix: dict) -> str:
    action = _esc(fix.get("action") or "none")
    target = _esc(fix.get("target") or "")
    reason = _esc(fix.get("reason") or "")
    target_part = f" on `{target}`" if target else ""
    reason_part = f" — {reason}" if reason else ""
    return f"• `{action}`{target_part}{reason_part}"


def _triage_finding_link(finding: dict) -> str:
    label = str(
        finding.get("label")
        or finding.get("investigation_id")
        or finding.get("id")
        or "earlier investigation"
    )
    raw_link = str(finding.get("link") or finding.get("url") or "")
    if raw_link.startswith("<") and raw_link.endswith(">"):
        return raw_link
    if raw_link:
        return f"<{_esc(raw_link)}|{_esc(label)}>"
    return _esc(label)


def triage_message(
    result: dict,
    investigation_id: str,
    *,
    reused_finding: dict | None = None,
) -> tuple[str, list]:
    """One alert-thread verdict reply with impact, fixes and the escalation button."""
    result = redact_all(dict(result or {}))
    reused_finding = redact_all(dict(reused_finding)) if reused_finding is not None else None
    verdict = str(result.get("verdict") or "")
    verdict_label = TRIAGE_VERDICT_LABELS.get(verdict, verdict or "Unknown")
    impact = _triage_impact_text(result.get("impact"))
    fixes = result.get("fixes") or []
    if reused_finding is not None:
        fixes = reused_finding.get("fixes") or []
    fix_lines = [_triage_fix_line(fix) for fix in fixes if isinstance(fix, dict)]
    lines = [
        f"*Verdict:* {_esc(verdict_label)}",
        f"*Impact:* {_esc(impact)}",
        "*Fixes:*",
        *(fix_lines or ["• None identified yet."]),
    ]
    outcome = result.get("outcome")
    if outcome == "group":
        lines.append(f"*Group with:* {_esc(result.get('group_with') or 'Earlier alert')}")
    elif outcome == "route":
        lines.append(f"*Route to:* {_esc(result.get('route_to') or 'On-call responder')}")
    if result.get("reason"):
        lines.append(f"*Reason:* {_esc(result['reason'])}")
    if reused_finding is not None:
        date = _esc(str(reused_finding.get("date") or reused_finding.get("created_at") or "unknown date")[:10])
        lines.append(f"Same root cause as {_triage_finding_link(reused_finding)} ({date})")
    if result.get("summary"):
        lines.append(_esc(result["summary"]))
    text = "\n".join(lines)
    blocks = [_section(TRIAGE_BLOCK_ID, text)]
    if result.get("outcome", "deeper") == "deeper" and reused_finding is None:
        blocks.append({
        "type": "actions",
        "block_id": "cinipal_triage_actions",
        "elements": [{
            "type": "button",
            "action_id": TRIAGE_ESCALATE_ACTION,
            "text": {"type": "plain_text", "text": "Continue Investigation"},
            "value": investigation_id,
        }],
    })
    return redact_all((text, blocks))


def feedback_modal_view(
    investigation_id: str,
    *,
    session_id: str | None = None,
    channel_id: str = "",
    message_ts: str = "",
    initial_description: str = "",
) -> dict:
    """Modal opened on thumbs down; requires a non-empty written description."""
    metadata = json.dumps(
        {
            "investigation_id": str(investigation_id or ""),
            "session_id": str(session_id or ""),
            "channel_id": str(channel_id or ""),
            "message_ts": str(message_ts or ""),
        },
        separators=(",", ":"),
    )
    element: dict = {
        "type": "plain_text_input",
        "action_id": FEEDBACK_DESC_ACTION,
        "multiline": True,
        "placeholder": {"type": "plain_text", "text": "Describe what was wrong or missing."},
        "max_length": 2000,
    }
    if initial_description:
        element["initial_value"] = initial_description[:2000]
    return {
        "type": "modal",
        "callback_id": FEEDBACK_MODAL_CALLBACK,
        "private_metadata": metadata,
        "title": {"type": "plain_text", "text": "What went wrong?"},
        "submit": {"type": "plain_text", "text": "Submit"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": (
                            "Tell us what was wrong with this investigation or answer. "
                            "A written description is required for thumbs down."
                        ),
                    }
                ],
            },
            {
                "type": "input",
                "block_id": FEEDBACK_DESC_BLOCK,
                "optional": False,
                "label": {"type": "plain_text", "text": "Description"},
                "element": element,
            },
        ],
    }


def status_message(line: str) -> tuple[str, list]:
    text = f":hourglass_flowing_sand: {line}"
    return text, [_section("cinipal_status", text)]


STOP_INVESTIGATION_ACTION = "stop_investigation"


def summary_message(
    line: str,
    *,
    proactive_posting: bool = True,
    pin_summary: bool = False,
    investigation_id: str | None = None,
) -> tuple[str, list]:
    """Single living agent summary message for an incident channel, with setting buttons."""
    text = f":hourglass_flowing_sand: {line}"
    proactive_label = f"Proactive posting: {'on' if proactive_posting else 'off'}"
    pin_label = f"Pin summary: {'on' if pin_summary else 'off'}"
    elements = [
        {
            "type": "button",
            "action_id": SETTING_PROACTIVE_ACTION,
            "text": {"type": "plain_text", "text": proactive_label},
            "value": "off" if proactive_posting else "on",
        },
        {
            "type": "button",
            "action_id": SETTING_PIN_ACTION,
            "text": {"type": "plain_text", "text": pin_label},
            "value": "off" if pin_summary else "on",
        },
        {
            "type": "button",
            "action_id": STOP_INVESTIGATION_ACTION,
            "text": {"type": "plain_text", "text": "Stop"},
            "style": "danger",
            "value": investigation_id or "stop",
        },
    ]
    blocks = [
        _section("cinipal_status", text),
        {
            "type": "actions",
            "block_id": "cinipal_summary_controls",
            "elements": elements,
        },
    ]
    return text, blocks


def error_message(what: str, detail: str, *, outcome: str | None = None, not_sent: bool = False) -> tuple[str, list]:
    # The detail is raw error text: escaped, so a `<!channel>` in it pings nobody.
    confirmation = "No fix was run. " if outcome == "not_applied" and not_sent else ""
    text = f":warning: {what}\n```{_slack_escape(_cut(redact(detail), 1500))}```\n{confirmation}Please take over by hand."
    return text, [_section("cinipal_error", text)]


DIVIDER = {"type": "divider"}


def _first_sentence(text: str) -> str:
    text = str(text or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def _ruled_out_entries(result: dict) -> list[dict]:
    """Extract ruled-out entries from either `ruled_out` or `hypotheses` (status == 'ruled_out')."""
    entries: list[dict] = []
    raw_ruled = result.get("ruled_out") or []
    if isinstance(raw_ruled, list) and raw_ruled:
        for r in raw_ruled:
            if not isinstance(r, dict):
                continue
            refs = r.get("evidence_refs") if isinstance(r.get("evidence_refs"), list) else []
            entries.append({
                "component": r.get("component") or "?",
                "why": r.get("why") or "",
                "evidence_refs": [str(x).strip() for x in refs if str(x or "").strip()],
            })
        return entries

    raw_hyps = result.get("hypotheses") or []
    if isinstance(raw_hyps, list):
        for h in raw_hyps:
            if not isinstance(h, dict) or h.get("status") != "ruled_out":
                continue
            refs = h.get("evidence_refs") if isinstance(h.get("evidence_refs"), list) else []
            entries.append({
                "component": h.get("component") or h.get("candidate_component") or "?",
                "why": h.get("reason") or h.get("status_reason") or h.get("statement") or "",
                "evidence_refs": [str(x).strip() for x in refs if str(x or "").strip()],
            })
    return entries


def _skill_sections(block_id: str, text: str, names, *, tail: str = "") -> list[dict]:
    lines = [f"*Skill*: `{_esc(name)}`" for name in dict.fromkeys(names)]
    separator = "\n" if tail else ""
    if not lines:
        return [_section(block_id, text + separator + tail)]
    attribution = "\n".join(lines)
    head_room = MAX_SECTION - len(tail) - len(separator) - 1
    if head_room - len(attribution) >= 3:
        text = f"{_cut(text, head_room - len(attribution))}{separator}{tail}\n{attribution}"
        return [_section(block_id, text)]
    blocks = [_section(block_id, _cut(text, head_room + 1) + separator + tail)]
    chunk = ""
    for line in lines:
        if len(chunk) + len(line) + 1 > MAX_SECTION:
            blocks.append(_section(f"{block_id}_skills_{len(blocks)}", chunk))
            chunk = ""
        chunk = f"{chunk}\n{line}" if chunk else line
    blocks.append(_section(f"{block_id}_skills_{len(blocks)}", chunk))
    return blocks


def _report_section(block_id: str, title: str, lines) -> dict:
    return _section(f"cinipal_root_cause_{block_id}", f"*{title}*\n" + ("\n".join(lines) or "none found"))


def _report_refs(item: dict) -> str:
    refs = ", ".join(_esc(ref) for ref in item.get("evidence_refs") or [])
    return f" (evidence: {refs})" if refs else ""


def _report_sections(result: dict, hypotheses) -> list[dict]:
    scope = result.get("scope") or {}
    impact = result.get("impact") or {}
    components = ", ".join(_esc(component) for component in scope.get("affected_components") or [])
    labels = {"confirmed": "Confirmed", "ruled_out": "Ruled out", "traced_downstream": "Traced downstream"}
    return [
        _report_section("scope", "Scope", [
            f"*Affected components*: {components or 'none found'}",
            f"*Time range*: {_esc(scope.get('time_range') or 'unknown')}",
        ]),
        _report_section("impact", "Impact", [_esc(impact.get("description") or "unknown") + _report_refs(impact)]),
        _report_section("anomalies", "Anomalies", [
            f"• {_esc(row.get('ts'))} — {_esc(row.get('component'))}: "
            f"{_esc(row.get('observed'))}{_report_refs(row)}"
            for row in result.get("anomalies") or []
        ]),
        _report_section("timeline", "Timeline", [
            f"• {_esc(row.get('ts'))} — {_esc(row.get('component'))}: "
            f"{_esc(row.get('event'))}{_report_refs(row)}"
            for row in result.get("timeline") or []
        ]),
        _report_section("hypotheses", "Hypotheses", [
            f"• *{labels[row['status']]}* — {_esc(row.get('candidate_component') or row.get('component'))}: "
            f"{_esc(row.get('statement'))} — {_esc(row.get('status_reason') or row.get('reason'))}{_report_refs(row)}"
            for row in hypotheses if row.get("status") in labels
        ]),
        _report_section("missing_or_contradictory", "Missing or contradictory evidence", [
            f"• {_esc(reason)}" for reason in result.get("missing_or_contradictory") or []
        ]),
    ]


def root_cause_message(
    result: dict,
    seen: dict | None = None,
    *,
    investigation_id: str | None = None,
    session_id: str | None = None,
    skill_names=(),
    hypotheses: list[dict] | None = None,
) -> tuple[str, list]:
    """`seen`: kb.seen_before() of the runbook the agent cites (the count is plain code), or None.
    The agent's text is escaped (a `<!channel>` in it pings nobody); the evidence block too,
    which Slack shows as the exact log text."""
    result = redact_all(result)
    if hypotheses is None:
        hypotheses = result.get("hypotheses") or []
    else:
        hypotheses = redact_all(hypotheses)
    rc = result.get("root_cause", {})
    esc = _esc
    verification = result.get("verification") or {}
    unverified = verification.get("verified") is False
    head = [":mag: *no verified root cause*"] if unverified else [
        ":mag: *Root cause found*",
        esc(rc.get("summary", "n/a")),
        "",
        f"*Component*: `{esc(rc.get('component', '?'))}`",
        f"*Trigger*: `{esc(rc.get('trigger_component', '?'))}`",
    ]
    if unverified and verification.get("reason"):
        head.append(f"*Verification*: {esc(verification['reason'])}")
    low = result.get("confidence") == "low"
    if low:
        head.insert(1, ":warning: Needs human confirmation. Confidence is low.")
    tail = []
    if seen and isinstance(seen.get("count"), int):
        word = "time" if seen["count"] == 1 else "times"
        tail.append(f"*Seen before*: {seen['count']} {word} (`{seen.get('source', '?')}`)")
    tail.append(f"*Confidence*: {esc(str(result.get('confidence', '?')).capitalize())}")
    tail.append(f"*Dashboard*: <{GRAFANA_PUBLIC_URL}{DASHBOARD_PATH}|Acme dashboard in Grafana>")
    web_app_url = (os.environ.get("WEB_APP_URL") or "").strip().rstrip("/")
    if web_app_url and investigation_id:
        tail.append(f"*Investigation*: <{_slack_escape(web_app_url)}/investigations/{_slack_escape(investigation_id)}|Open in Cinipal>")
    tail_text = "\n".join(tail)
    head_text = _cut("\n".join(head), MAX_SECTION - len(tail_text) - 1)
    head_blocks = _skill_sections("cinipal_root_cause", head_text, redact_all(list(skill_names)), tail=tail_text)
    blocks = [head_blocks[0], {
        "type": "context",
        "block_id": "cinipal_root_cause_confidence_explanation",
        "elements": [{"type": "mrkdwn", "text": CONFIDENCE_EXPLANATION}],
    }]
    if low and investigation_id:
        blocks.append({
            "type": "actions",
            "block_id": "cinipal_root_cause_confirmation",
            "elements": [{
                "type": "button",
                "action_id": CONFIRM_ROOT_CAUSE_ACTION,
                "text": {"type": "plain_text", "text": "Confirm root cause"},
                "value": investigation_id,
            }],
        })
    blocks.extend(_report_sections(result, hypotheses))

    raw_chain = [c for c in (result.get("causal_chain") or []) if isinstance(c, dict)]
    if raw_chain:
        nodes: list[str] = []
        for idx, link in enumerate(raw_chain):
            fc = str(link.get("from_component") or "?").strip()
            tc = str(link.get("to_component") or "?").strip()
            if idx == 0 or (nodes and nodes[-1] != fc):
                nodes.append(fc)
            nodes.append(tc)
        chain_lines = [f"*Causal chain*: `{' -> '.join(esc(n) for n in nodes)}`"]
        for link in raw_chain:
            fc = esc(link.get("from_component") or "?")
            tc = esc(link.get("to_component") or "?")
            mech = esc(_first_sentence(link.get("mechanism") or ""))
            refs = [
                esc(str(r).strip())
                for r in (link.get("evidence_refs") or [])
                if isinstance(r, str) and r.strip()
            ]
            if refs:
                refs_text = ", ".join(f"`{r}`" for r in refs)
                chain_lines.append(f"• `{fc}` -> `{tc}`: {mech} (evidence: {refs_text})")
            else:
                chain_lines.append(f"• `{fc}` -> `{tc}`: {mech}")
    else:
        chain_lines = ["*Causal chain*: no chain"]
    from .causal import fix_target_mismatch_reason

    mismatch = fix_target_mismatch_reason(result)
    if mismatch:
        chain_lines.append(f":warning: *Fix target mismatch*: {esc(mismatch)}")
    blocks += [DIVIDER, _section("cinipal_root_cause_chain", "\n".join(chain_lines))]

    ev_lines = []
    for ev in result.get("evidence", []):
        kind = ev.get("kind")
        label = "Loki query" if kind == "log" else "Prometheus query" if kind == "metric" else "Source"
        link = f"  <{_slack_escape(ev['source_url'])}|{label}>" if ev.get("source_url") else ""
        ref = f"  (ref: {esc(ev['id'])})" if ev.get("id") else ""
        if kind == "log":
            excerpt = _slack_escape(_cut(str(ev.get("excerpt", "")), 300).replace("`", "'"))
            ev_lines.append(f"• {_time(ev.get('ts'))}  `{excerpt}`{ref}{link}")
        elif kind == "metric":
            query = _slack_escape(_cut(str(ev.get("query", "")), 300).replace("`", "'"))
            ev_lines.append(f"• {_time(ev.get('ts'))}  metric `{query}` = *{_num(ev.get('value'))}*{ref}{link}")
        else:
            excerpt = _slack_escape(_cut(str(ev.get("excerpt", "")), 300))
            unavailable = " (unavailable)" if ev.get("status") == "unavailable" else ""
            ev_lines.append(f"• {_slack_escape(kind or 'citation')}: {excerpt}{unavailable}{ref}{link}")
    evidence_blocks = []
    if ev_lines:
        # verbatim: Slack keeps the log lines exact (no auto links), so they still match Loki.
        evidence_blocks.append(DIVIDER)
        chunk = "*Evidence*"
        block_id = "cinipal_root_cause_evidence"
        for line in ev_lines:
            if len(chunk) + len(line) + 1 > MAX_SECTION:
                evidence_blocks.append(_section(block_id, chunk, verbatim=True))
                chunk, block_id = "", f"cinipal_root_cause_evidence_{len(evidence_blocks)}"
            chunk = f"{chunk}\n{line}" if chunk else line
        evidence_blocks.append(_section(block_id, chunk, verbatim=True))

    ruled = _ruled_out_entries(result)
    ruled_blocks = []
    if ruled:
        lines = ["*Ruled out*"]
        for r in ruled:
            comp = esc(r["component"])
            why = esc(_first_sentence(r["why"]))
            refs = [esc(ref) for ref in r["evidence_refs"]]
            if refs:
                refs_text = ", ".join(f"`{ref}`" for ref in refs)
                lines.append(f"• `{comp}`: {why} (evidence: {refs_text})")
            else:
                lines.append(f"• `{comp}`: {why}")
        ruled_blocks = [DIVIDER, _section("cinipal_root_cause_ruled_out", "\n".join(lines))]
    # Reserve space for the issue link, feedback, reinvestigate, and ruled-out blocks.
    extra = 2  # feedback actions + possible issue accessory
    if investigation_id:
        extra += 1  # reinvestigate
    room = MAX_MESSAGE_BLOCKS - len(blocks) - len(ruled_blocks) - extra
    blocks.extend((evidence_blocks + head_blocks[1:])[:room])
    blocks.extend(ruled_blocks)
    blocks.append(feedback_actions_block(investigation_id, session_id))
    if investigation_id:
        blocks.append(reinvestigate_block(investigation_id))
    text = "no verified root cause" if unverified else f"Root cause: {esc(rc.get('summary', 'n/a'))}"
    return redact_all((_cut(text), blocks))


ISSUE_BLOCK_ID = "cinipal_issue"


def issue_link_block(issue: dict, investigation_id: str) -> dict:
    block = _section(ISSUE_BLOCK_ID, f"*Issue*: {_esc(issue['title'])}")
    block["accessory"] = {
        "type": "button", "action_id": "issue_unlink", "text": {"type": "plain_text", "text": "Unlink"},
        "value": f"{issue['id']}:{investigation_id}",
    }
    return block


def issue_unlinked_block(user_id: str) -> dict:
    return _section(ISSUE_BLOCK_ID, f"*Issue*: none (unlinked by <@{user_id}>)")


def with_issue_block(msg: tuple[str, list], block: dict) -> tuple[str, list]:
    """The root cause message with `block` as its only issue line, under the first section."""
    text, blocks = msg
    rest = [b for b in blocks if b.get("block_id") != ISSUE_BLOCK_ID]
    return text, rest[:1] + [block] + rest[1:]


def issue_proposal_message(proposal: dict, decision: str | None = None) -> tuple[str, list]:
    """The proposal for a new issue. `decision` replaces the buttons."""
    title = _esc(proposal["title"])
    lines = [":pushpin: *New issue?*", title, f"*Component*: `{_esc(proposal['component'])}`"]
    if decision is None:
        lines.append("No known issue matches this root cause. Nothing is created before someone approves.")
    blocks = [_section("cinipal_issue_proposal_text", "\n".join(lines))]
    if decision is None:
        blocks.append({
            "type": "actions",
            "block_id": "cinipal_issue_proposal",
            "elements": [
                {"type": "button", "action_id": "issue_approve", "style": "primary",
                 "text": {"type": "plain_text", "text": "Create issue"}, "value": proposal["id"]},
                {"type": "button", "action_id": "issue_dismiss",
                 "text": {"type": "plain_text", "text": "Dismiss"}, "value": proposal["id"]},
            ],
        })
    else:
        blocks.append(_section("cinipal_issue_proposal", decision))
    return f"New issue proposed: {title}", blocks


_WRITE_REFUSALS = {
    "action_guardrail_blocked": "Routed to normal review: an organization guardrail blocks this action.",
    "action_not_allowlisted": "Routed to normal review: this action is not on the organization allowlist.",
    "org_write_disabled": "Write access is off for this organization. This is a recommendation only.",
    "connection_write_disabled": "Write access is off for this connection. This is a recommendation only.",
}


def write_refusal_text(reason: str) -> str | None:
    return _WRITE_REFUSALS.get(reason)


def fix_proposal_message(
    fix: dict,
    proposal_id: str,
    decision: str | None = None,
    *,
    target_warning: str | None = None,
    signin_url: str | None = None,
    write_refusal: str | None = None,
) -> tuple[str, list]:
    """The fix proposal. `decision` is None (show buttons), or a line like
    'Approved by <@U123>' that replaces the buttons. A proposal that is not runnable
    (see fix_plan) has no buttons and says that a person must decide."""
    plan = fix_plan(fix)
    # The agent's action (when not on the list), target and reason are escaped.
    action = _esc(fix.get("action") or "not given")
    target = _esc(plan["service"] or fix.get("target") or "not given")
    lines = [":wrench: *Suggested fix*", f"*Action*: `{action}`"]
    if plan["params"]:
        lines.append(f"*Parameter*: {_param_text(plan)}")
    revertible = fix.get("revertible")
    revert_value = {True: "yes", False: "no"}[revertible] if isinstance(revertible, bool) else "not given"
    lines += [
        f"*Target*: `{target}`",
        f"*Risk level*: {_esc(fix.get('risk_level') or 'not given')}",
        f"*Duration*: {_esc(fix.get('duration') or 'not given')}",
        f"*Revertible*: {revert_value}",
        f"*Why*: {_esc(fix.get('reason') or 'not given')}",
    ]
    if fix.get("revert_plan"):
        lines.append(f"*Revert plan*: {_esc(fix['revert_plan'])}")
    if fix.get("would_worsen"):
        lines.append(f"*Could make things worse*: {_esc(redact(fix['would_worsen']))}")
    if fix.get("expected_outcome"):
        lines.append(f"*Expected outcome*: {_esc(fix['expected_outcome'])}")
    if target_warning:
        lines.append(f":warning: *Target mismatch*: {_esc(target_warning)}")
    if write_refusal and (refusal := write_refusal_text(write_refusal)):
        lines.append(refusal)
        return f"Suggested fix: {action} (recommendation only)", [
            _section("cinipal_fix_proposal", "\n".join(lines)),
        ]
    if not plan["runnable"]:
        lines.append(f"_Routed to normal review: {_esc(plan['why_not'])} This is a suggestion only and needs a person: "
                     f"I will not run anything. A person must decide what to do._")
        return f"Suggested fix: {action} (needs a person)", [_section("cinipal_fix_proposal", "\n".join(lines))]
    lines.append("*Runs as*: the person who clicks Approve. Nothing runs before that.")
    blocks = [_section("cinipal_fix_proposal_text", "\n".join(lines))]
    evidence = fix.get("evidence") or []
    if evidence:
        refs = ["*Evidence ledger references*"]
        for item in evidence:
            ref = _esc(item["id"])
            link = item.get("citation_url")
            label = f"<{_esc(link)}|{ref}>" if link else f"`{ref}`"
            time_range = f"{_esc(item.get('range_start') or '?')} to {_esc(item.get('range_end') or '?')}"
            refs.append(f"• {label}: {_esc(item['query'])} ({time_range}); result hash `{_esc(item['result_hash'])}`")
        blocks.append(_section("cinipal_fix_evidence", "\n".join(refs)))
    blocks.append(DIVIDER)
    if decision is None:
        if signin_url:
            blocks.append(_section("cinipal_fix_signin", f"<{_esc(signin_url).replace('|', '%7C')}|Sign in to approve>"))
        blocks.append({
            **_section("cinipal_fix_status", "*Needs approval*"),
            "accessory": {
                "type": "static_select",
                "action_id": "dismiss_fix",
                "placeholder": {"type": "plain_text", "text": "More actions"},
                "options": [{
                    "text": {"type": "plain_text", "text": "Dismiss"},
                    "value": proposal_id,
                }],
            },
        })
        blocks.append({
            "type": "actions",
            "block_id": "cinipal_fix_proposal",
            "elements": [
                {"type": "button", "action_id": "approve_fix", "style": "primary",
                 "text": {"type": "plain_text", "text": "Approve"}, "value": proposal_id},
                {"type": "button", "action_id": "deny_fix", "style": "danger",
                 "text": {"type": "plain_text", "text": "Deny"}, "value": proposal_id},
            ],
        })
    else:
        blocks.append(_section("cinipal_fix_proposal", decision))
    return f"Suggested fix: {action} on {target}", blocks


# The fake incident of the judge button ended (judge.py). Its fix proposals stop working.
RESET_TEXT = "This incident was reset. Nothing was run."   # the demo system was reset
ENDED_TEXT = "This incident has ended. Nothing was run."   # resolved, or archived with no fault on


def ended_click_message(text: str) -> tuple[str, list]:
    """The reply to an Approve or Deny click on a proposal of an ended judge incident."""
    return text, [_section("cinipal_fix_ended", f":recycle: {text}")]


def check_target_message(target: str, outcome: str) -> tuple[str, list]:
    text = (
        f":warning: Fix outcome: {outcome.replace('_', ' ').capitalize()} on `{_esc(target)}`. "
        "Do not retry automatically. Check the target, then file a new request."
    )
    return text, [_section("cinipal_check_target", text)]


def fix_result_message(fix: dict, http_status: int, approved_by: str) -> tuple[str, list]:
    ok = 200 <= http_status < 300
    icon = ":gear:" if ok else ":warning:"
    plan = fix_plan(fix)
    with_params = f" with {_param_text(plan)}" if plan["params"] else ""
    target = plan["service"] or fix.get("target") or "?"
    text = (f"{icon} Ran `{plan['action']}`{with_params} on `{target}` as {approver_label(approved_by)}. "
            f"HTTP status {http_status}. " + ("Now I check that it recovered." if ok else "The fix call failed."))
    return text, [_section("cinipal_fix_result", text)]


def approver_label(user_id: str) -> str:
    if re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", user_id):
        return "a Cinipal user"
    return f"<@{_esc(user_id)}>"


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
        _section("cinipal_recovery", f"{head}\n{result.get('summary', '')}"),
        DIVIDER,
        _section("cinipal_recovery_metric", metric),
    ]


# ---------- questions in the channel (feature A) ----------

ASK_MAX_WORDS = 140      # the prompt asks for 120; this is a hard cut
ASK_MAX_EVIDENCE = 3
OUTSIDE_TEXT = "I work in incident channels."


def _slack_escape(text: str) -> str:
    """Slack wants &, < and > escaped in message text."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _esc(value) -> str:
    """_slack_escape for any value the agent gave (None and numbers too)."""
    return _slack_escape(str(value if value is not None else ""))


def _cut_words(text: str, n: int) -> str:
    """Keep the first n words (and the spacing between them)."""
    words = list(re.finditer(r"\S+", text))
    if len(words) <= n:
        return text
    return text[: words[n - 1].end()] + "..."


def ask_looking_message() -> tuple[str, list]:
    text = "Looking..."
    return text, [_section("cinipal_answer_status", f":mag: {text}")]


def ask_outside_message() -> tuple[str, list]:
    return OUTSIDE_TEXT, [_section("cinipal_answer_outside", OUTSIDE_TEXT)]


def ask_answer_message(
    result: dict,
    *,
    investigation_id: str | None = None,
    session_id: str | None = None,
    skill_names=(),
) -> tuple[str, list]:
    """The answer to a question: block `cinipal_answer`, then log lines in `cinipal_answer_evidence`
    (one per line, in backticks), then metric points in `cinipal_answer_metrics`."""
    answer = _cut_words(redact(str(result.get("answer") or "").strip()), ASK_MAX_WORDS) or "I have no answer."
    answer = _slack_escape(answer)
    blocks = _skill_sections("cinipal_answer", answer, skill_names)
    evidence = [e for e in result.get("evidence") or [] if isinstance(e, dict)][:ASK_MAX_EVIDENCE]
    logs = [e for e in evidence if e.get("kind") == "log" and str(e.get("excerpt") or "").strip()]
    metrics = [e for e in evidence if e.get("kind") == "metric"]
    if logs:
        lines = ["*Evidence*"]
        for ev in logs:
            excerpt = _slack_escape(_cut(redact(str(ev["excerpt"]).strip()), 300).replace("`", "'"))
            lines.append(f"• {_time(ev.get('ts'))}  `{excerpt}`")
        blocks.append(_section("cinipal_answer_evidence", "\n".join(lines), verbatim=True))
    if metrics:
        lines = [f"• {_time(ev.get('ts'))}  metric `{_slack_escape(redact(str(ev.get('query', ''))).replace('`', "'"))}` = "
                 f"*{_num(ev.get('value'))}*" for ev in metrics]
        blocks.append(_section("cinipal_answer_metrics", "\n".join(lines), verbatim=True))
    blocks.append(feedback_actions_block(investigation_id, session_id))
    return _cut(answer, 300), blocks


def ask_problem_message(text: str) -> tuple[str, list]:
    """A reply in the answer's place when no answer could be made (no session, agent error).
    The text can hold raw error text: escaped, so a `<!channel>` in it pings nobody."""
    text = f":warning: {_slack_escape(redact(text))}"
    return text, [_section("cinipal_answer", _cut(text, 1500))]


def limit_refused_message(text: str) -> tuple[str, list]:
    """Short refusal line posted in an alert channel when an auto investigation hits a limit."""
    clean = f":no_entry_sign: {_slack_escape(redact(text))}"
    return clean, [_section("cinipal_limit_refused", _cut(clean, 1500))]


def preflight_message() -> tuple[str, list]:
    text = "Preflight check. Click the button once."
    return text, [
        _section("cinipal_preflight_text", text),
        {"type": "actions", "block_id": "cinipal_preflight",
         "elements": [{"type": "button", "action_id": "preflight_click",
                       "text": {"type": "plain_text", "text": "Click"}, "value": "preflight"}]},
    ]


def cap_notification_message(
    *,
    trigger_class: str,
    window: str,
    threshold_pct: int,
    used: int,
    limit_value: int,
    resets_at_iso: str,
    block_manual_work: bool = False,
) -> tuple[str, list]:
    """Slack notification posted to the org's cap_notify_channel when a threshold or 100% is reached."""
    period = "Monthly" if window == "month" else "Daily"
    if threshold_pct >= 100:
        pause_note = "New automated work is paused"
        if block_manual_work:
            pause_note = "New automated and manual work are paused"
        text = (
            f":warning: {period} {trigger_class} usage cap reached "
            f"(100%: {used}/{limit_value}). {pause_note} until {resets_at_iso} or until the cap is raised."
        )
    else:
        text = (
            f":bell: {period} {trigger_class} usage cap reached {threshold_pct}% "
            f"({used}/{limit_value}). Resets at {resets_at_iso}."
        )
    safe = _slack_escape(redact(text))
    return _cut(safe, 300), [_section("cinipal_cap_notify", _cut(safe, 1500))]


def cap_refused_message(
    *,
    reason: str,
    resets_at_iso: str | None = None,
    manual: bool = False,
) -> tuple[str, list]:
    """Short notice when a new investigation is paused by an org usage cap."""
    kind = "Manual work is paused" if manual else "Automated investigations are paused"
    until = f" until {resets_at_iso}" if resets_at_iso else ""
    text = f":no_entry_sign: {kind} ({reason}){until} or until an admin raises the cap."
    safe = _slack_escape(redact(text))
    return _cut(safe, 300), [_section("cinipal_cap_refused", _cut(safe, 1500))]


def budget_refused_message(
    *,
    budget_class: str,
    window: str,
    limit: int,
    resets_at_iso: str | None = None,
) -> tuple[str, list]:
    """Short notice when a new investigation is refused by the hourly/daily investigation budget."""
    until = f" Resets at {resets_at_iso}." if resets_at_iso else ""
    text = (
        f":no_entry_sign: Investigation budget reached for `{budget_class}` "
        f"({limit}/{window}).{until}"
    )
    safe = _slack_escape(redact(text))
    return _cut(safe, 300), [_section("cinipal_budget_refused", _cut(safe, 1500))]


def review_message(assessment: dict) -> tuple[str, list]:
    """Short Slack block for the post-incident self-assessment (M13-05, REQ-KNW-135)."""
    rc = _esc(assessment.get("root_cause_right", "unknown"))
    reason = _esc(redact(str(assessment.get("root_cause_reason", ""))))
    conf = assessment.get("confidence", 0.0)
    try:
        conf_str = f"{float(conf):.2f}"
    except (TypeError, ValueError):
        conf_str = "0.00"
    missing = [redact(str(x)) for x in (assessment.get("missing_data") or []) if str(x).strip()]
    faster = [redact(str(x)) for x in (assessment.get("faster_path") or []) if str(x).strip()]
    lines = [
        f":memo: *Post-incident self-assessment* (confidence `{conf_str}`)",
        f"*Root cause right:* `{rc}`" + (f" — {reason}" if reason else ""),
    ]
    if missing:
        lines.append("*Missing data:* " + "; ".join(_esc(m) for m in missing[:3]))
    if faster:
        lines.append("*Faster path:* " + "; ".join(_esc(f) for f in faster[:3]))
    body = _cut("\n".join(lines), 1500)
    text = _cut(f"Self-assessment: root_cause_right={rc}, confidence={conf_str}", 300)
    return text, [_section("cinipal_self_assessment", body)]


def repeat_message(
    runbook_path: str,
    *,
    permalink: str | None = None,
    channel: str = "",
    alert_rule: str = "",
) -> tuple[str, list]:
    """Slack notice linking to earlier work with an 'Investigate anyway' button (M13-05, REQ-KNW-138)."""
    safe_rb = _esc(runbook_path)
    if permalink:
        line = f"Repeats earlier work: <{_esc(permalink)}> (`{safe_rb}`)"
        plain = f"Repeats earlier work: {permalink} ({runbook_path})"
    else:
        line = f"Repeats earlier work: `{safe_rb}`"
        plain = f"Repeats earlier work: {runbook_path}"
    btn_value = json.dumps({"channel": channel, "alert_rule": alert_rule, "runbook_path": runbook_path})
    blocks = [
        _section("cinipal_repeat_notice", line),
        {
            "type": "actions",
            "block_id": "cinipal_repeat_actions",
            "elements": [
                {
                    "type": "button",
                    "action_id": "investigate_anyway",
                    "text": {"type": "plain_text", "text": "Investigate anyway"},
                    "value": btn_value,
                }
            ],
        },
    ]
    return _cut(plain, 300), blocks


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
            # Escaped after the cut, so no half `&amp;` and no `<!channel>` from a tool input.
            return _esc(_cut(f"Running {part.get('name', 'tool')}: {redact(detail)}", 200))
    except (AttributeError, TypeError):
        return None
    return None


def setup_checklist_message(decision: dict) -> tuple[str, list]:
    """The onboarding gate message: one row per integration and Connect for each missing one."""
    integrations = decision.get("integrations") or {}
    rows = sorted(integrations.values(), key=lambda row: (not row.get("required"), row.get("integration") or ""))
    missing = [row for row in rows if row.get("required") and row.get("status") != "connected"]
    text = "Setup is not complete; investigations are paused."
    lines = [
        ":construction: *Finish Cinipal setup*",
        "Investigations do not start while this checklist is open.",
    ]
    blocks = [_section("cinipal_setup_checklist", "\n".join(lines))]
    shown = rows[:40]  # Slack accepts at most 50 blocks; the intro, footer and dividers need room.
    for row in shown:
        key = str(row.get("integration") or "unknown")
        label = str(row.get("label") or row.get("status") or "Not connected")
        count = row.get("connections") or 0
        count_text = f" ({count} connection{'s' if count != 1 else ''})" if count else ""
        row_text = f"*{_esc(key)}*{_esc(count_text)} — {_esc(label)}"
        detail = redact(str(row.get("detail") or "")).strip()
        if detail:
            row_text += f"\n`{_esc(_cut(detail, 180))}`"
        block = {
            "type": "section",
            "block_id": f"setup_{re.sub(r'[^A-Za-z0-9_-]', '_', key)[:80]}",
            "text": {"type": "mrkdwn", "text": _cut(row_text, 500)},
        }
        if row.get("required") and row.get("status") != "connected":
            block["accessory"] = {
                "type": "button",
                "action_id": CONNECT_ACTION,
                "text": {"type": "plain_text", "text": "Connect"},
                "value": key[:1800],
                "url": INTEGRATIONS_URL,
            }
        blocks.append(block)
    if len(rows) > len(shown):
        blocks.append(_section("cinipal_setup_more", f"…and {len(rows) - len(shown)} more integrations."))
    if not decision.get("indexing_complete"):
        blocks.append(_section(
            "cinipal_setup_indexing", ":hourglass_flowing_sand: Waiting for the knowledge index to finish."
        ))
    elif missing:
        blocks.append(_section("cinipal_setup_indexing_done", "Knowledge indexing is complete."))
    fallback_items = ", ".join(f"{row.get('integration')}: {row.get('status')}" for row in missing[:5])
    if fallback_items:
        text += " Missing: " + fallback_items
    return text, blocks[:50]

def paging_decision_message(row: dict, investigation_id: str, *, approval_url: str | None = None) -> tuple[str, list]:
    outcome = "Close awaits approval" if approval_url else row["decision"].replace("_", " ").capitalize()
    refs = ", ".join(_esc(ref) for ref in row["evidence_ids"]) or "None"
    text = (
        f"*{_esc(outcome)}* · Page `{_esc(row['page_id'])}` · {row['time_to_decision_s']}s from firing\n"
        f"{_esc(row['reason'])}\n*Evidence*: {refs}"
    )
    if approval_url:
        text += f"\n<{_esc(approval_url)}|Review the close request>"
    return redact_all((text, [_section("cinipal_paging_decision", text), feedback_actions_block(investigation_id)]))
