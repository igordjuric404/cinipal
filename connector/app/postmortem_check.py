"""Plain-code grounding check and approval save path for postmortem drafts (M13-06).

Implements REQ-KNW-143 and REQ-KNW-144:
- Every postmortem references the single shared skill id ``postmortem``.
- Drops any suggested alert whose ``evidence_ref`` is unknown or whose PromQL/LogQL
  metric or label identifiers do not appear in the investigation's cited evidence.
- Drops any suggested test whose ``evidence_ref`` is not in the cited evidence.
- Writes ``kb/postmortems/<id>.md`` only on an explicit human Approve decision;
  Discard or no click writes nothing.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from . import kb

SKILL_ID = "postmortem"

# PromQL/LogQL keywords and aggregators that are not metric or label names.
_QUERY_KEYWORDS = frozenset({
    "sum", "avg", "min", "max", "count", "rate", "irate", "increase", "delta",
    "histogram_quantile", "quantile", "topk", "bottomk", "by", "without", "on",
    "ignoring", "group_left", "group_right", "bool", "and", "or", "unless",
    "offset", "abs", "ceil", "floor", "round", "clamp", "clamp_min", "clamp_max",
    "changes", "resets", "deriv", "predict_linear", "avg_over_time", "sum_over_time",
    "max_over_time", "min_over_time", "count_over_time", "absent", "absent_over_time",
    "vector", "scalar", "time", "sort", "sort_desc", "label_replace", "label_join",
    "json", "logfmt", "unwrap", "line_format", "true", "false", "inf", "nan",
})

_IDENT_RE = re.compile(r"\b([a-zA-Z_:][a-zA-Z0-9_:]{2,})\b")
_QUOTED_RE = re.compile(r'"[^"]*"|\'[^\']*\'')
_DURATION_RE = re.compile(r"^\d+[smhdwy]$")


def _extract_query_identifiers(expression: str) -> set[str]:
    """Extract metric and label names from a PromQL/LogQL expression."""
    without_quotes = _QUOTED_RE.sub(" ", expression or "")
    out: set[str] = set()
    for match in _IDENT_RE.finditer(without_quotes):
        ident = match.group(1)
        lower = ident.lower()
        if lower in _QUERY_KEYWORDS or _DURATION_RE.match(lower):
            continue
        out.add(ident)
    return out


def _evidence_index(cited_evidence: Iterable[Any]) -> tuple[set[str], str]:
    """Build (known_refs, combined_evidence_text) from an investigation's evidence list.

    Supports either plain string items (current ``evidence`` list) or dicts with
    ``id``/``ref``/``evidence_ref`` and ``text``/``detail``/``metric``/``labels`` fields
    (forward-compatible with M07 typed citations).
    """
    refs: set[str] = set()
    chunks: list[str] = []
    for idx, item in enumerate(cited_evidence or (), start=1):
        refs.add(f"ev-{idx}")
        if isinstance(item, str):
            text = item.strip()
            if text:
                refs.add(text)
                chunks.append(text)
        elif isinstance(item, Mapping):
            for key in ("id", "ref", "evidence_ref"):
                val = item.get(key)
                if isinstance(val, str) and val.strip():
                    refs.add(val.strip())
            for val in item.values():
                if isinstance(val, str) and val.strip():
                    chunks.append(val.strip())
                elif isinstance(val, (list, tuple)):
                    chunks.extend(str(x) for x in val if x is not None)
                elif isinstance(val, Mapping):
                    for k, v in val.items():
                        chunks.append(f"{k}={v}")
    return refs, "\n".join(chunks)


def _ref_known(evidence_ref: Any, known_refs: set[str]) -> bool:
    if not isinstance(evidence_ref, str) or not evidence_ref.strip():
        return False
    ref = evidence_ref.strip()
    return ref in known_refs


def filter_postmortem(
    draft: Mapping[str, Any],
    cited_evidence: Iterable[Any],
) -> dict[str, Any]:
    """Validate and filter suggested_alerts and suggested_tests against cited evidence.

    Returns ``{"draft": cleaned, "dropped_alerts": [...], "dropped_tests": [...]}``.
    """
    known_refs, evidence_text = _evidence_index(cited_evidence)
    cleaned = copy.deepcopy(dict(draft))
    cleaned["skill_id"] = SKILL_ID

    kept_alerts: list[dict[str, Any]] = []
    dropped_alerts: list[dict[str, Any]] = []
    for alert in cleaned.get("suggested_alerts") or []:
        if not isinstance(alert, Mapping):
            continue
        ref = alert.get("evidence_ref")
        expr = str(alert.get("expression") or "")
        identifiers = _extract_query_identifiers(expr)
        if not _ref_known(ref, known_refs):
            dropped_alerts.append({**dict(alert), "drop_reason": "unknown evidence_ref"})
            continue
        if not identifiers or not all(ident in evidence_text for ident in identifiers):
            dropped_alerts.append({**dict(alert), "drop_reason": "metric or label not in cited evidence"})
            continue
        kept_alerts.append(dict(alert))

    kept_tests: list[dict[str, Any]] = []
    dropped_tests: list[dict[str, Any]] = []
    for test_item in cleaned.get("suggested_tests") or []:
        if not isinstance(test_item, Mapping):
            continue
        if not _ref_known(test_item.get("evidence_ref"), known_refs):
            dropped_tests.append({**dict(test_item), "drop_reason": "unknown evidence_ref"})
            continue
        kept_tests.append(dict(test_item))

    cleaned["suggested_alerts"] = kept_alerts
    cleaned["suggested_tests"] = kept_tests
    return {
        "draft": cleaned,
        "dropped_alerts": dropped_alerts,
        "dropped_tests": dropped_tests,
    }


def render_postmortem(draft: Mapping[str, Any], incident_id: str) -> str:
    """Render a postmortem draft into the shared template Markdown."""
    title = str(draft.get("title") or incident_id).strip()
    lines = [
        "---",
        f"skill: {SKILL_ID}",
        f"incident: {incident_id}",
        "---",
        "",
        f"# Postmortem: {title}",
        "",
        "## Summary",
        str(draft.get("summary") or "").strip(),
        "",
        "## Impact",
        str(draft.get("impact") or "").strip(),
        "",
        "## Timeline",
    ]
    for row in draft.get("timeline") or []:
        lines.append(f"- {row['time']} — {row['event']} (`{row['evidence_ref']}`)")
    lines.extend(["", "## Root cause chain"])
    for idx, link in enumerate(draft.get("root_cause_chain") or [], start=1):
        lines.append(f"{idx}. {link['step']} (`{link['evidence_ref']}`)")
    lines.extend([
        "",
        "## Detection",
        str(draft.get("detection") or "").strip(),
        "",
        "## What went well",
    ])
    for item in draft.get("what_went_well") or []:
        lines.append(f"- {item}")
    lines.extend(["", "## Follow-up"])
    for item in draft.get("follow_up") or []:
        lines.append(f"- {item}")
    lines.extend(["", "## Suggested alerts"])
    for alert in draft.get("suggested_alerts") or []:
        lines.append(f"- **{alert['name']}** — `{alert['expression']}` — {alert['why']} (`{alert['evidence_ref']}`)")
    lines.extend(["", "## Suggested tests"])
    for test_item in draft.get("suggested_tests") or []:
        lines.append(f"- {test_item['description']} (`{test_item['evidence_ref']}`)")
    return "\n".join(lines).rstrip() + "\n"


def handle_postmortem_decision(
    decision: str | None,
    postmortem_id: str,
    draft: Mapping[str, Any],
    now: datetime,
    *,
    incident_id: str | None = None,
    kb_dir: str | None = None,
) -> dict[str, Any]:
    """Write ``kb/postmortems/<id>.md`` only on ``decision == 'approve'``; no-op otherwise."""
    if decision != "approve":
        return {"saved": False, "path": None, "skill_id": SKILL_ID}
    body = render_postmortem(draft, incident_id=incident_id or postmortem_id)
    rel = kb.save_postmortem(postmortem_id, body, now, kb_dir=kb_dir)
    return {"saved": True, "path": rel, "skill_id": SKILL_ID}
