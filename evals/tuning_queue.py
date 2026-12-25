"""Tuning queue writer for post-incident self-assessments and runbook diffs (M13-05, REQ-KNW-136).

Reads self-assessments (from `/data/assessments.jsonl` or `GET /assessments`) and
optional `runbooks/history/` diffs, and writes `status: draft` candidate YAML files
under `evals/queue/<id>.yaml`. Never modifies `/kb`, `agent/prompt-*.md`, or any
eval case file automatically — every item waits for human approval.
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from typing import Any, Iterable

import yaml


def _safe_id(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (raw or "item").strip()).strip("-")
    return cleaned or "item"


def enqueue_assessments(
    assessments: Iterable[dict[str, Any]],
    queue_dir: str | Path,
) -> list[Path]:
    """Write `status: draft` YAML items for assessments needing human tuning review."""
    out_dir = Path(queue_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for idx, item in enumerate(assessments, start=1):
        rc_right = str(item.get("root_cause_right", "unknown")).lower()
        missing = list(item.get("missing_data") or [])
        faster = list(item.get("faster_path") or [])
        if rc_right == "yes" and not missing and not faster:
            continue

        item_id = _safe_id(str(item.get("id") or f"assessment-{idx}"))
        kind = "candidate_case" if rc_right == "no" else "prompt_note"
        draft = {
            "id": item_id,
            "status": "draft",
            "kind": kind,
            "source": "self_assessment",
            "incident_id": item.get("incident_id") or item.get("channel") or "",
            "ts": item.get("ts") or "",
            "root_cause_right": rc_right,
            "root_cause_reason": item.get("root_cause_reason") or "",
            "missing_data": missing,
            "faster_path": faster,
            "confidence": item.get("confidence", 0.0),
            "requires_human_approval": True,
        }
        dest = out_dir / f"{item_id}.yaml"
        dest.write_text(yaml.safe_dump(draft, sort_keys=False), encoding="utf-8")
        written.append(dest)
    return written


def enqueue_runbook_diffs(
    kb_dir: str | Path,
    queue_dir: str | Path,
) -> list[Path]:
    """Write `status: draft` tuning notes for approved runbook edits in `runbooks/history/`."""
    kb_root = Path(kb_dir)
    history_dir = kb_root / "runbooks" / "history"
    runbooks_dir = kb_root / "runbooks"
    if not history_dir.is_dir():
        return []

    out_dir = Path(queue_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for old_file in sorted(history_dir.glob("*.md")):
        # History files are typically `<runbook_id>-<timestamp>.md` or `<runbook_id>.md`.
        stem = old_file.stem
        runbook_id = stem.split("-20")[0] if "-20" in stem else stem
        current_file = runbooks_dir / f"{runbook_id}.md"
        if not current_file.is_file():
            continue
        diff_lines = list(
            difflib.unified_diff(
                old_file.read_text(encoding="utf-8").splitlines(),
                current_file.read_text(encoding="utf-8").splitlines(),
                fromfile=f"runbooks/history/{old_file.name}",
                tofile=f"runbooks/{current_file.name}",
                lineterm="",
            )
        )
        if not diff_lines:
            continue
        item_id = _safe_id(f"runbook-diff-{stem}")
        draft = {
            "id": item_id,
            "status": "draft",
            "kind": "runbook_correction",
            "source": "runbooks_history",
            "runbook_id": runbook_id,
            "diff": "\n".join(diff_lines),
            "requires_human_approval": True,
        }
        dest = out_dir / f"{item_id}.yaml"
        dest.write_text(yaml.safe_dump(draft, sort_keys=False), encoding="utf-8")
        written.append(dest)
    return written


def load_assessments_file(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                out.append(obj)
        except json.JSONDecodeError:
            continue
    return out
