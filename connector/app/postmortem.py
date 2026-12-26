"""Postmortem draft (M10-10): the channel record and the first analysis in, a proposal out.

The `postmortem` agent turn writes the content. Plain code takes timestamps and event ids
from the record, orders the sections by the template, redacts, and stores the draft as a
`postmortem` knowledge proposal. Nothing is posted or written to the knowledge base here.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone

from . import kb, postmortem_check, verify
from .audit_redact import load_redaction_patterns
from .skills import SkillStore
from .store import events as store_events
from .store import knowledge_proposals

TURN = "postmortem"
VERDICTS = ("correct", "off", "lacking_visibility")
SUGGESTION_KINDS = ("alert", "test")
NONE = "none recorded"
FIX_EVENTS = frozenset({"fix_approved", "fix_executed", "fix_failed"})
NOISE_EVENTS = frozenset({
    "call_attempt", "permission_checked", "policy_check", "limit_check_unavailable", "scratchpad_updated",
})
MAX_ROWS = 300
MAX_EVENT_CHARS = 1500
MAX_INVESTIGATION_CHARS = 20000

DEFAULT_TEMPLATE = """# Postmortem: <title>

## Summary
## Impact
## Timeline
## Five whys
## Initial analysis comparison
## What went well
## What did not go well
## Action items (with suggested owners)
## Suggested alerts and tests
"""

_SECTION_PATTERNS = (
    ("summary", r"summary|overview"),
    ("severity", r"severity"),
    ("duration", r"duration"),
    ("impact", r"impact"),
    ("timeline", r"timeline"),
    ("initial", r"initial|comparison"),
    ("whys", r"\bwhys?\b|root[- ]cause"),
    ("well", r"went well|went right"),
    ("not_well", r"did ?n[o']t|did not|went wrong|went poorly|went badly|well and not|not go well"),
    ("actions", r"action|follow"),
    ("alerts", r"\balerts?\b"),
    ("tests", r"\btests?\b"),
)


def utc_time(value) -> str:
    """An event time as `YYYY-MM-DDTHH:MM:SSZ`, or "" when it cannot be read."""
    try:
        at = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_record(events: list[dict]) -> list[dict]:
    """The events that can be cited, oldest first, each with a UTC time."""
    rows = [
        {"id": str(e["id"]), "time": utc_time(e.get("ts")), "type": e.get("type") or "",
         "data": e.get("data") or {}}
        for e in events
        if e.get("id") and e.get("type") not in NOISE_EVENTS
    ]
    return sorted((r for r in rows if r["time"]), key=lambda r: r["time"])


def initial_investigation(rows: list[dict]) -> tuple[dict, str]:
    """The data of the latest `root_cause_posted` event and its id, or ({}, "")."""
    for row in reversed(rows):
        if row["type"] == "root_cause_posted":
            return row["data"].get("analysis") or row["data"], row["id"]
    return {}, ""


def _record_text(rows: list[dict]) -> str:
    if len(rows) > MAX_ROWS:
        rows = rows[:50] + rows[50 - MAX_ROWS:]
    lines = []
    for r in rows:
        data = {k: v for k, v in r["data"].items() if not (r["type"] == "root_cause_posted" and k == "analysis")}
        text = json.dumps(data, sort_keys=True, default=str)[:MAX_EVENT_CHARS]
        lines.append(f"{r['id']} | {r['time']} | {r['type']} | {text}")
    return "\n".join(lines)


def template_sections(template: str) -> list[tuple[str, tuple[str, ...]]]:
    """`(heading, section keys)` in template order. A template without headings gives the default."""
    text = re.sub(r"\A---\n.*?\n---\n", "", str(template or "").replace("\r\n", "\n"), flags=re.S)
    text = re.sub(r"^```.*?^```[^\n]*$", "", text, flags=re.S | re.M)
    headings = [(len(m[1]), m[2].strip()) for m in re.finditer(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", text, re.M)]
    if any(level > 1 for level, _ in headings):
        headings = [h for h in headings if h[0] > 1]
    if not headings:
        return template_sections(DEFAULT_TEMPLATE)
    out = []
    for _, heading in headings:
        keys = [k for k, pattern in _SECTION_PATTERNS if re.search(pattern, heading, re.I)]
        if "initial" in keys and "whys" in keys:
            keys.remove("whys")
        out.append((heading, tuple(keys)))
    return out


def _text(value) -> str:
    return str(value or "").strip()


def _items(value) -> list[dict]:
    return [dict(x) for x in value or [] if isinstance(x, Mapping)]


def _strings(value) -> list[str]:
    return [_text(x) for x in value or [] if _text(x)]


def ground(result: Mapping, rows: list[dict], investigation: Mapping, initial_id: str) -> dict:
    """The model's answer, with every time and event id checked against the record."""
    by_id = {r["id"]: r for r in rows}
    draft = dict(result)
    draft["skill_id"] = postmortem_check.SKILL_ID

    timeline = [
        {"time": by_id[x["source"]]["time"], "event": _text(x.get("event")), "source": x["source"]}
        for x in _items(draft.get("timeline"))
        if x.get("source") in by_id and _text(x.get("event"))
    ]
    if not timeline:
        timeline = [{"time": r["time"], "event": r["type"].replace("_", " "), "source": r["id"]} for r in rows]
    draft["timeline"] = sorted(timeline, key=lambda x: x["time"])

    def reconcile(point: Mapping) -> dict:
        out = dict(point)
        cited = out.get("event_id") in by_id
        if not cited:
            out["event_id"] = initial_id or (rows[0]["id"] if rows else "")
        if not cited or out.get("verdict") not in VERDICTS:
            out["verdict"] = "lacking_visibility"
        return out

    analysis = draft.get("initial_analysis")
    analysis = dict(analysis) if isinstance(analysis, Mapping) else {}
    if initial_id and _text(analysis.get("root_cause")):
        draft["initial_analysis"] = {
            **reconcile(analysis),
            "claims": [reconcile(c) for c in _items(analysis.get("claims")) if _text(c.get("claim"))],
        }
    else:
        draft["initial_analysis"] = {}

    evidence = list(investigation.get("evidence") or [])
    evidence += [{"id": r["id"], "text": json.dumps(r["data"], default=str)} for r in rows]
    draft = postmortem_check.filter_postmortem(draft, evidence)["draft"]
    draft["suggested_alerts_tests"] = [
        {**x, "event_id": x.get("event_id") if x.get("event_id") in by_id else ""}
        for x in _items(draft.get("suggested_alerts_tests"))
        if x.get("kind") in SUGGESTION_KINDS and _text(x.get("text"))
    ]
    return draft


def redact_for_storage(value, patterns=None, key: str = ""):
    """M06 redaction on every text. Times and event ids come from the record and stay as they are."""
    if patterns is None:
        patterns = load_redaction_patterns(required=True)
    if key in ("time", "source", "event_id", "evidence_ref"):
        return value
    if isinstance(value, dict):
        return {k: redact_for_storage(v, patterns, k) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_for_storage(v, patterns, key) for v in value]
    return verify.redact_result(value, patterns=patterns)


def _bullets(lines: list[str]) -> list[str]:
    return [f"- {line}" for line in lines]


def _point(label: str, point: Mapping) -> str:
    cite = f" (event `{point['event_id']}`)" if point.get("event_id") else ""
    note = f" {_text(point.get('note'))}" if _text(point.get("note")) else ""
    return f"- **{point['verdict']}**: {label}.{note}{cite}".replace("..", ".")


def _section(key: str, draft: Mapping, rows: list[dict], owners: bool) -> list[str]:
    if key in ("summary", "severity", "duration", "impact"):
        return [_text(draft.get(key))] if _text(draft.get(key)) else []
    if key == "timeline":
        return [f"- {x['time']} — {x['event']} (event `{x['source']}`)" for x in draft.get("timeline") or []]
    if key == "initial":
        analysis = draft.get("initial_analysis") or {}
        if not analysis:
            return []
        return [_point(_text(analysis["root_cause"]), analysis)] + [
            _point(_text(c["claim"]), c) for c in analysis.get("claims") or []
        ]
    if key == "whys":
        return [f"{n}. {why}" for n, why in enumerate(_strings(draft.get("five_whys")), start=1)]
    if key == "well":
        return _bullets(_strings(draft.get("what_went_well")))
    if key == "not_well":
        return _bullets(_strings(draft.get("what_did_not")))
    if key == "actions":
        lines = []
        for item in _items(draft.get("action_items")):
            if not _text(item.get("text")):
                continue
            owner = _text(item.get("owner_suggested")) if owners else ""
            lines.append(f"- {_text(item['text'])}" + (f" (suggested owner: {owner})" if owner else ""))
        if lines and not any(r["type"] in FIX_EVENTS for r in rows):
            lines.insert(0, f"- Fix applied: {NONE}")
        return lines
    ideas = [x for x in draft.get("suggested_alerts_tests") or [] if x["kind"] == key.removesuffix("s")]
    lines = [f"- {key.removesuffix('s').title()}: {_text(x['text'])}"
             + (f" (event `{x['event_id']}`)" if x.get("event_id") else "") for x in ideas]
    if key == "alerts":
        lines += [f"- Alert **{a.get('name')}**: `{a.get('expression')}` — {a.get('why')} (`{a.get('evidence_ref')}`)"
                  for a in draft.get("suggested_alerts") or []]
    else:
        lines += [f"- Test: {t.get('description')} (`{t.get('evidence_ref')}`)" for t in draft.get("suggested_tests") or []]
    return lines


def render(draft: Mapping, rows: list[dict], template: str | None, title: str) -> str:
    """The draft as Markdown, with the template's headings in the template's order."""
    template = template or DEFAULT_TEMPLATE
    sections = template_sections(template)
    owners = bool(re.search(r"\bowners?\b", template, re.I))
    covered = {k for _, keys in sections for k in keys}
    extra = {_text(x.get("heading")).lower(): _text(x.get("text")) for x in _items(draft.get("extra_sections"))}
    out = [f"# Postmortem: {title}"]
    for heading, keys in sections:
        if not keys:
            body = [extra[heading.lower()]] if extra.get(heading.lower()) else []
        else:
            body = []
            for key in keys:
                body += _section(key, draft, rows, owners)
            if "impact" in keys:
                body += [f"{k.title()}: {_text(draft.get(k)) or NONE}"
                         for k in ("severity", "duration") if k not in covered]
        out += ["", f"## {heading}", "\n".join(body) or NONE]
    return "\n".join(out) + "\n"


def generate(
    store,
    org_id: str,
    incident_id: str,
    *,
    run_turn: Callable[[dict, str | None], dict],
    template_skill: str | None = None,
    description: str = "",
    channel_name: str = "",
) -> dict:
    """Draft a postmortem. `run_turn(input, investigation_id)` runs the agent turn.

    Returns `{"ok": True, "draft", "markdown", "proposal"}` or `{"ok": False, "error"}`."""
    events = store_events.list_events(store, org_id, incident_id=incident_id)
    rows = build_record(events)
    if not rows and not description.strip():
        return {"ok": False, "error": "no channel record and no description"}
    investigation, initial_id = initial_investigation(rows)
    investigation_id = next((e["investigation_id"] for e in reversed(events) if e.get("investigation_id")), None)
    template = SkillStore(store, org_id).body(template_skill) if template_skill else None

    res = run_turn({
        "incident_id": incident_id,
        "channel_record": _record_text(rows),
        "initial_investigation": json.dumps(investigation, default=str)[:MAX_INVESTIGATION_CHARS],
        "template": template or DEFAULT_TEMPLATE,
        "description": description,
    }, investigation_id)
    if not res.get("ok") or not isinstance(res.get("result"), Mapping):
        return {"ok": False, "error": res.get("error") or "the postmortem turn gave no result"}

    patterns = load_redaction_patterns(required=True)
    draft = redact_for_storage(ground(res["result"], rows, investigation, initial_id), patterns)
    title = redact_for_storage(channel_name or incident_id, patterns)
    markdown = render(draft, rows, template, title)
    proposal = knowledge_proposals.create_proposal(
        store,
        org_id,
        kind="postmortem",
        source="investigation",
        target_path=f"incidents/postmortem-{kb.clean_id(incident_id) or 'incident'}.md",
        title=f"Postmortem: {title}",
        body=markdown,
        investigation_id=investigation_id,
        slack_channel_id=incident_id,
        metadata={"draft": draft, "template_skill": template_skill if template else None},
    )
    return {"ok": True, "draft": draft, "markdown": markdown, "proposal": proposal}
