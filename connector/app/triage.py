"""Pure triage verdict and root-cause reuse decisions (M05-04)."""

from __future__ import annotations

import re
from typing import Any

VERDICTS: tuple[str, ...] = ("address_now", "address_soon", "alert_needs_update")
TRIAGE_TURN = "triage"
_KEY_CLEAN_RE = re.compile(r"[^a-z0-9_.:-]+")
_UNKNOWN_KEYS = frozenset({"unknown", "none", "null", "n/a", "na"})


def clean_root_cause_key(value: Any) -> str:
    """Normalize a model-proposed key without inventing one."""
    key = str(value or "").strip().lower().replace(" ", "-")
    return _KEY_CLEAN_RE.sub("", key).strip(":-")[:200]


def reusable_root_cause_key(value: Any) -> str:
    """The normalized key, or an empty string for values too vague to reuse safely."""
    key = clean_root_cause_key(value)
    return "" if key in _UNKNOWN_KEYS else key


def root_cause_key(result: dict) -> str:
    """Return the explicit model key, or derive `<component>:<fix action>` when possible."""
    explicit = clean_root_cause_key(result.get("root_cause_key"))
    if explicit:
        return explicit
    component = str((result.get("root_cause") or {}).get("component") or result.get("component") or "")
    action = str((result.get("fix") or {}).get("action") or "")
    if not action:
        fixes = result.get("fixes") or []
        if fixes and isinstance(fixes[0], dict):
            action = str(fixes[0].get("action") or "")
    if not component or not action or action.strip().lower() == "none":
        return ""
    parts = [clean_root_cause_key(part) for part in (component, action)]
    return ":".join(part for part in parts if part) if all(parts) else ""


def fixes_of_result(result: dict | None) -> list[dict]:
    """Normalize the triage `fixes` list and the investigate singleton `fix` to one list."""
    if not isinstance(result, dict):
        return []
    fixes = result.get("fixes")
    if isinstance(fixes, list):
        return [dict(fix) for fix in fixes if isinstance(fix, dict)]
    fix = result.get("fix")
    return [dict(fix)] if isinstance(fix, dict) else []


def result_from_analysis_payload(payload: dict | None) -> dict | None:
    """Extract an investigate/triage result object from one ledger `analysis` payload."""
    if not isinstance(payload, dict):
        return None
    result = payload.get("result")
    if isinstance(result, dict):
        return result
    if isinstance(payload.get("root_cause"), dict) or isinstance(payload.get("fix"), dict):
        return payload
    return None


def kb_entry_id(result: dict | None) -> str:
    """The runbook/incident-note id cited in `seen_before.source`, when there is one."""
    if not isinstance(result, dict):
        return ""
    source = str((result.get("seen_before") or {}).get("source") or "").strip()
    if not source or source == "none":
        return ""
    name = source.rsplit("/", 1)[-1]
    return name.removesuffix(".md")


def _created_key(row: dict) -> str:
    return str(row.get("created_at") or "")


def _row_id(row: dict) -> str:
    return str(row.get("investigation_id") or row.get("id") or "")


def _same_identifier(row: dict, identifier: str) -> bool:
    ident = str(identifier or "").strip()
    if not ident:
        return False
    return ident in {
        _row_id(row),
        str(row.get("root_cause_key") or ""),
        str(row.get("kb_entry_id") or ""),
    }


def find_reuse(
    investigations: list[dict],
    proposed_key: str,
    matched_finding: str | None = None,
    *,
    exclude_id: str | None = None,
) -> dict | None:
    """Choose an earlier finding from stored identifiers, never from the model's claim alone.

    Reuse is allowed when the stored `root_cause_key` is equal. The `matched_finding`
    hint is never sufficient on its own. As a transition bridge, a finding whose KB
    entry id is named exactly may also be reused: the KB entry itself is the stored
    root-cause identity.
    """
    key = reusable_root_cause_key(proposed_key)
    rows = [row for row in investigations if _row_id(row) != str(exclude_id or "")]
    key_matches = [
        row for row in rows
        if key and reusable_root_cause_key(row.get("root_cause_key")) == key
    ]
    matched = str(matched_finding or "").strip()
    if matched:
        named = next((row for row in rows if _same_identifier(row, matched)), None)
        if named in key_matches:
            return named
        if named and matched == str(named.get("kb_entry_id") or "") and matched != "none":
            return named
    if not key_matches:
        return None
    return sorted(key_matches, key=_created_key, reverse=True)[0]
