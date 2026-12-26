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
    source: str = "investigation",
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
        "steering": description,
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
        source=source if source in ("investigation", "chat", "integration") else "investigation",
        target_path=f"incidents/postmortem-{kb.clean_id(incident_id) or 'incident'}.md",
        title=f"Postmortem: {title}",
        body=markdown,
        investigation_id=investigation_id,
        slack_channel_id=incident_id if incident_id and not str(incident_id).startswith("web-") else None,
        metadata={
            "draft": draft,
            "template_skill": template_skill if template else None,
            "version": 1,
            "versions": [{"version": 1, "body": markdown}],
            "steering": description,
        },
    )
    return {"ok": True, "draft": draft, "markdown": markdown, "proposal": proposal}


# ---------- M10-11: agreement, requests, posting and the edit loop ----------

EDIT_TURN = "postmortem_edit"
STEERING_MAX = 2000
NOT_RESOLVED = "not resolved yet"
RESOLVE_ACTION = "incident_resolve"
EDIT_ACTION = "postmortem_edit"
AGREE_RESOLVE = frozenset({"incident_resolved", "resolve_clicked", "resolved"})
AGREE_ARCHIVE = frozenset({"incident_archived", "channel_archived", "archived"})
REQUEST_RE = re.compile(r"\bpost[- ]?mortems?\b", re.I)
CHANNEL_URL_RE = re.compile(
    r"(?:https?://)?(?:[a-z0-9-]+\.)?slack\.com/archives/([A-Z0-9]+)|<#([A-Z0-9]+)(?:\|[^>]*)?>|\b([CGD][A-Z0-9]{8,})\b",
    re.I,
)
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", re.M)


def _event_type(event: Mapping) -> str:
    return str(event.get("type") or "")


def _event_data(event: Mapping) -> dict:
    data = event.get("data")
    return data if isinstance(data, Mapping) else {}


def agreed(channel_events: list[dict]) -> bool:
    """True when the room agreed the incident is closed (D15: Resolve click, judge resolve, or archive)."""
    return agreement_reason(channel_events) is not None


def agreement_reason(channel_events: list[dict]) -> str | None:
    """Why the room counts as agreed, or None while the incident is still open."""
    for event in channel_events or []:
        kind = _event_type(event)
        data = _event_data(event)
        how = str(data.get("how") or data.get("end_kind") or "").lower()
        topic = str(data.get("topic") or data.get("text") or "").lower()
        if kind in AGREE_ARCHIVE or how == "archived":
            return "the channel was archived"
        if kind == "resolve_clicked" or data.get("source") == "resolve_button":
            return "a member clicked Resolve"
        if kind in AGREE_RESOLVE or how == "resolved" or "status: resolved" in topic:
            return "the incident was marked resolved"
        if kind == "judge_ended" and how in ("resolved", "archived"):
            return "the incident was marked resolved" if how == "resolved" else "the channel was archived"
    return None


def is_request(text: str, skill_names: tuple[str, ...] | list[str] = ()) -> bool:
    """A mention asks for a postmortem when it names the word or a postmortem skill."""
    raw = str(text or "")
    if REQUEST_RE.search(raw):
        return True
    lowered = raw.lower()
    for name in skill_names:
        token = str(name or "").strip().lower()
        if token and (token == "postmortem" or "postmortem" in token) and re.search(rf"\b{re.escape(token)}\b", lowered):
            return True
    return False


def steering_text(text: str, skill_names: tuple[str, ...] | list[str] = ()) -> str:
    """The mention text after the postmortem keyword or skill name, capped at 2000 characters."""
    raw = REQUEST_RE.sub(" ", str(text or ""))
    for name in skill_names:
        token = str(name or "").strip()
        if token:
            raw = re.sub(rf"\b{re.escape(token)}\b", " ", raw, flags=re.I)
    return re.sub(r"\s+", " ", raw).strip()[:STEERING_MAX]


def channel_id_from_url(value: str) -> str:
    """A Slack channel id from a channel link, a <#C…> mention, or a bare id."""
    text = str(value or "").strip()
    if not text:
        return ""
    match = CHANNEL_URL_RE.search(text)
    if not match:
        return ""
    return next((part for part in match.groups() if part), "").upper()


def validate_web_request(description: str | None, channel_url: str | None) -> dict:
    """REQ-WF-071: one of description or channel_url is required."""
    desc = str(description or "").strip()[:STEERING_MAX]
    url = str(channel_url or "").strip()
    if not desc and not url:
        return {"ok": False, "error": "description or channel_url is required"}
    channel_id = channel_id_from_url(url) if url else ""
    if url and not channel_id:
        return {"ok": False, "error": "channel_url is not a Slack channel link"}
    return {"ok": True, "description": desc, "channel_url": url, "channel_id": channel_id}


def split_sections(markdown: str) -> list[tuple[str, str]]:
    """`(heading, body)` for each `##` section. Text before the first heading is kept as `""`."""
    text = str(markdown or "").replace("\r\n", "\n")
    matches = list(HEADING_RE.finditer(text))
    if not matches:
        return [("", text)]
    out = []
    if matches[0].start() > 0:
        out.append(("", text[: matches[0].start()]))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[match.end() : end].strip("\n")
        out.append((match.group(2).strip(), body))
    return out


def join_sections(sections: list[tuple[str, str]]) -> str:
    parts = []
    for heading, body in sections:
        if not heading:
            if body.strip():
                parts.append(body.rstrip())
            continue
        parts.append(f"## {heading}\n{body}".rstrip())
    return "\n\n".join(parts).rstrip() + "\n"


def mentioned_section(instruction: str, markdown: str) -> str:
    """The draft heading named in the follow-up, or empty when none is named."""
    text = str(instruction or "").lower()
    for heading, _ in split_sections(markdown):
        if heading and heading.lower() in text:
            return heading
    return ""


def named_section(instruction: str, markdown: str) -> str:
    """The draft heading named in the follow-up, or the closest heading, or the first section."""
    headings = [h for h, _ in split_sections(markdown) if h]
    if not headings:
        return ""
    named = mentioned_section(instruction, markdown)
    if named:
        return named
    text = str(instruction or "").lower()
    words = set(re.findall(r"[a-z0-9]+", text))
    best, score = headings[0], 0
    for heading in headings:
        hit = len(words & set(re.findall(r"[a-z0-9]+", heading.lower())))
        if hit > score:
            best, score = heading, hit
    return best


def replace_section(markdown: str, heading: str, new_body: str) -> str:
    """Rewrite only `heading`. Every other section stays as it was."""
    wanted = str(heading or "").strip().lower()
    sections = split_sections(markdown)
    found = False
    out = []
    for name, body in sections:
        if name and name.lower() == wanted:
            out.append((name, str(new_body or "").strip()))
            found = True
        else:
            out.append((name, body))
    if not found and wanted:
        out.append((heading.strip(), str(new_body or "").strip()))
    return join_sections(out)


def section_body(markdown: str, heading: str) -> str:
    wanted = str(heading or "").strip().lower()
    for name, body in split_sections(markdown):
        if name.lower() == wanted:
            return body
    return ""


def draft_message(proposal: dict, reason: str = "", decision: str | None = None) -> tuple[str, list]:
    """The draft in Slack: reason line, body, then Approve and Edit (runbook draft pattern)."""
    body = str(proposal.get("body") or "")
    version = (proposal.get("metadata") or {}).get("version") or 1
    lines = [":memo: *Postmortem draft*"]
    if reason:
        lines.append(reason)
    lines.append(f"Version {version}. Nothing is saved until a person clicks Approve.")
    if decision is None:
        lines.append("Approve saves it. Edit lets you refine a section in this thread.")
    intro = "\n".join(lines)
    shown = body if len(body) <= 2900 else body[:2890] + "\n…"
    blocks = [
        {"type": "section", "block_id": "postmortem_draft_intro", "text": {"type": "mrkdwn", "text": intro}},
        {"type": "section", "block_id": "postmortem_draft",
         "text": {"type": "mrkdwn", "text": shown, "verbatim": True}},
    ]
    if decision is None:
        value = proposal["id"]
        blocks.append({
            "type": "actions",
            "block_id": "postmortem_draft_actions",
            "elements": [
                {"type": "button", "action_id": "knowledge_proposal_approve", "style": "primary",
                 "text": {"type": "plain_text", "text": "Approve"}, "value": value},
                {"type": "button", "action_id": EDIT_ACTION,
                 "text": {"type": "plain_text", "text": "Edit"}, "value": value},
            ],
        })
    else:
        blocks.append({"type": "section", "block_id": "postmortem_draft_decision",
                       "text": {"type": "mrkdwn", "text": decision}})
    fallback = "Postmortem draft: Approve or Edit."
    if reason:
        fallback = f"{reason} {fallback}"
    return fallback, blocks


def resolve_message() -> tuple[str, list]:
    text = "If the room agrees this incident is resolved, click Resolve to draft a postmortem."
    return text, [
        {"type": "section", "block_id": "incident_resolve_intro", "text": {"type": "mrkdwn", "text": text}},
        {"type": "actions", "block_id": "incident_resolve_actions", "elements": [
            {"type": "button", "action_id": RESOLVE_ACTION, "style": "primary",
             "text": {"type": "plain_text", "text": "Resolve"}, "value": "resolve"},
        ]},
    ]


def pointer_message() -> tuple[str, list]:
    text = "A postmortem draft is in the incident thread."
    return text, [{"type": "section", "block_id": "postmortem_pointer", "text": {"type": "mrkdwn", "text": text}}]


def latest_proposal(store, org_id: str, incident_id: str) -> dict | None:
    rows = [
        row for row in knowledge_proposals.list_proposals(store, org_id, kind="postmortem")
        if row.get("slack_channel_id") == incident_id or (row.get("metadata") or {}).get("incident_id") == incident_id
    ]
    proposed = [row for row in rows if row.get("state") == "proposed"]
    pool = proposed or rows
    return pool[-1] if pool else None


def version_body(proposal: Mapping, version: int | None = None) -> str:
    versions = list((proposal.get("metadata") or {}).get("versions") or [])
    if version is None:
        return str(proposal.get("body") or "")
    for row in versions:
        if int(row.get("version") or 0) == int(version):
            return str(row.get("body") or "")
    return ""


def edit_draft(
    store,
    org_id: str,
    proposal_id: str,
    *,
    instruction: str,
    run_turn: Callable[[dict, str | None], dict],
    incident_id: str = "",
) -> dict:
    """Rewrite only the named section and keep the previous version readable."""
    proposal = knowledge_proposals.get_proposal(store, org_id, proposal_id)
    if proposal is None or proposal.get("kind") != "postmortem":
        return {"ok": False, "error": "postmortem draft not found"}
    if proposal.get("state") != "proposed":
        return {"ok": False, "error": "only a proposed draft can be edited"}
    instruction = str(instruction or "").strip()[:STEERING_MAX]
    if not instruction:
        return {"ok": False, "error": "edit instruction is required"}
    current = str(proposal.get("body") or "")
    heading = named_section(instruction, current)
    cid = incident_id or proposal.get("slack_channel_id") or ""
    events = store_events.list_events(store, org_id, incident_id=cid) if cid else []
    rows = build_record(events)
    res = run_turn({
        "incident_id": cid or proposal_id,
        "current_draft": current,
        "section": heading,
        "instruction": instruction,
        "channel_record": _record_text(rows),
    }, proposal.get("investigation_id"))
    if not res.get("ok") or not isinstance(res.get("result"), Mapping):
        return {"ok": False, "error": res.get("error") or "the postmortem edit turn gave no result"}
    result = res["result"]
    chosen = str(result.get("section") or heading).strip() or heading
    if chosen.lower() not in {h.lower() for h, _ in split_sections(current) if h}:
        chosen = heading
    new_body = str(result.get("text") or "").strip()
    if not new_body:
        return {"ok": False, "error": "the edit turn returned an empty section"}
    patterns = load_redaction_patterns(required=True)
    new_body = redact_for_storage(new_body, patterns)
    markdown = replace_section(current, chosen, new_body)
    meta = dict(proposal.get("metadata") or {})
    versions = list(meta.get("versions") or [{"version": 1, "body": current}])
    next_version = int(meta.get("version") or len(versions) or 1) + 1
    versions.append({"version": next_version, "body": markdown, "section": chosen})
    updated = knowledge_proposals.revise_proposed_body(
        store, org_id, proposal_id, body=markdown,
        metadata_patch={"version": next_version, "versions": versions, "last_edit": instruction, "section": chosen},
    )
    return {"ok": True, "proposal": updated, "markdown": markdown, "section": chosen, "version": next_version}
