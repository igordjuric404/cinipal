"""Repeat-work detection and linking before starting an investigate turn (M13-05, REQ-KNW-138)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable


@dataclass(frozen=True)
class RepeatMatch:
    alert_rule: str
    runbook_id: str
    runbook_path: str
    note_path: str
    permalink: str | None = None
    prior_channel: str | None = None


def _parse_front_matter(text: str) -> dict[str, str]:
    """Parse flat YAML front matter (`key: value`) from a KB incident note."""
    if not text.startswith("---"):
        return {}
    lines = text.splitlines()
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^\s*([A-Za-z0-9_-]+)\s*:\s*(.+?)\s*$", line)
        if m:
            out[m.group(1).lower()] = m.group(2).strip().strip("\"'")
    return out


def _normalize_rule(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (name or "").lower())


def find_repeat_match(
    alert_rule: str,
    kb_dir: str | Path,
    *,
    standin_incidents: Iterable[dict[str, Any]] | None = None,
) -> RepeatMatch | None:
    """Match an incoming alert rule against `/kb/incidents/*.md` front matter (`alert:` + `runbook:`).

    If a matching prior incident exists in `standin_incidents` (or the note's own
    `permalink:` / `channel:` front matter), its channel permalink is attached.
    """
    target_norm = _normalize_rule(alert_rule)
    if not target_norm:
        return None

    incidents_dir = Path(kb_dir) / "incidents"
    if not incidents_dir.is_dir():
        return None

    standin_list = list(standin_incidents or ())
    # Sort newest-first by filename so the latest matching note wins deterministically.
    for note in sorted(incidents_dir.glob("*.md"), reverse=True):
        fm = _parse_front_matter(note.read_text(encoding="utf-8"))
        note_alert = fm.get("alert", "")
        runbook_id = fm.get("runbook", "")
        if not note_alert or not runbook_id:
            continue
        if _normalize_rule(note_alert) != target_norm:
            continue

        runbook_path = (
            runbook_id if runbook_id.endswith(".md") else f"runbooks/{runbook_id}.md"
        )
        permalink = fm.get("permalink") or None
        prior_channel = fm.get("channel") or None

        if not permalink and standin_list:
            for inc in standin_list:
                inc_alert = str(inc.get("alert") or inc.get("alertname") or "")
                inc_runbook = str(inc.get("runbook") or "")
                if _normalize_rule(inc_alert) == target_norm and (
                    not inc_runbook or inc_runbook == runbook_id
                ):
                    permalink = inc.get("permalink") or None
                    prior_channel = inc.get("channel") or prior_channel
                    if permalink:
                        break

        return RepeatMatch(
            alert_rule=alert_rule,
            runbook_id=runbook_id,
            runbook_path=runbook_path,
            note_path=f"incidents/{note.name}",
            permalink=permalink,
            prior_channel=prior_channel,
        )
    return None


def gate_or_investigate(
    alert_rule: str,
    channel: str,
    *,
    kb_dir: str | Path,
    run_investigate: Callable[[], Any],
    post_repeat: Callable[[RepeatMatch], Any],
    standin_incidents: Iterable[dict[str, Any]] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Skip `investigate` and post a repeat link on a match, unless `force=True` (`Investigate anyway`)."""
    if not force:
        match = find_repeat_match(alert_rule, kb_dir, standin_incidents=standin_incidents)
        if match is not None:
            post_repeat(match)
            return {"skipped": True, "channel": channel, "match": match}
    result = run_investigate()
    return {"skipped": False, "channel": channel, "result": result}
