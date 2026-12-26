"""Eval case intake: turn a human incident record markdown file into a redacted `draft` case (M13-02)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "connector") not in sys.path:
    sys.path.insert(0, str(ROOT / "connector"))

from app.messages import redact  # noqa: E402
from evals.lib.cases import validate_case  # noqa: E402

_SLUG_RE = re.compile(r"[^a-z0-9-]+")


def _slugify(raw: str) -> str:
    slug = _SLUG_RE.sub("-", raw.strip().lower()).strip("-")
    return slug or "incident-case"


def _parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Parse simple `key: value` YAML-style front matter if present."""
    if not text.startswith("---\n"):
        return {}, text
    parts = text.split("\n---\n", 1)
    if len(parts) != 2:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[0].splitlines()[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    return meta, parts[1]


def _extract_section(body: str, heading: str) -> str:
    pat = re.compile(rf"^##+\s+{re.escape(heading)}\s*$(.*?)(?=^##+\s+|\Z)", re.I | re.M | re.S)
    m = pat.search(body)
    return m.group(1).strip() if m else ""


def intake_markdown(record_path: Path, *, record_ref: str | None = None) -> dict[str, Any]:
    """Read a human incident markdown record, redact secrets, and build a validated `draft` case.

    Never sets `status: approved`. Sets `redaction_checked: true` only after running redaction.
    """
    raw_text = Path(record_path).read_text(encoding="utf-8")
    redacted_text = redact(raw_text)
    redaction_ran = True

    meta, body = _parse_front_matter(redacted_text)
    cid = _slugify(meta.get("id") or Path(record_path).stem)
    rule_name = meta.get("alert") or "UnknownAlert"
    fired_at = meta.get("fired_at") or "1970-01-01T00:00:00Z"
    window_start = meta.get("window_start") or fired_at
    window_end = meta.get("window_end") or fired_at
    component = meta.get("component") or "unknown-component"
    trigger = meta.get("trigger") or None
    if trigger and trigger.lower() in ("null", "none"):
        trigger = None

    summary = _extract_section(body, "Root Cause") or meta.get("summary") or "Human incident record summary."
    summary = summary.splitlines()[0].strip()

    chain_section = _extract_section(body, "Causal Chain")
    chain: list[dict[str, str]] = []
    for line in chain_section.splitlines():
        clean = line.strip().lstrip("-*• ").strip()
        if not clean:
            continue
        if "|" in clean:
            claim, ev = [p.strip() for p in clean.split("|", 1)]
        else:
            claim, ev = clean, str(record_ref or record_path)
        chain.append({"claim": redact(claim), "evidence_ref": redact(ev)})
    if not chain:
        chain.append({"claim": redact(summary), "evidence_ref": str(record_ref or record_path)})

    fix_action = meta.get("fix_action")
    fix: dict[str, Any] | None = None
    if fix_action and fix_action.lower() not in ("null", "none"):
        fix = {"action": fix_action, "params": {}}

    case: dict[str, Any] = {
        "id": cid,
        "source": "production-incident",
        "alert": {
            "rule_name": redact(rule_name),
            "labels": {"service": redact(meta.get("service") or component)},
            "fired_at": fired_at,
        },
        "window": {"start": window_start, "end": window_end},
        "reference": {
            "root_cause": {
                "component": redact(component),
                "trigger": redact(trigger) if trigger else None,
                "summary": redact(summary),
            },
            "chain": chain,
        },
        "fix": fix,
        "record_ref": str(record_ref or record_path),
        "reviewers": [],
        "status": "draft",
        "redaction_checked": redaction_ran,
    }
    return validate_case(case)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert a human incident markdown record into a draft eval case.")
    parser.add_argument("record", type=Path, help="Path to the human incident record markdown file")
    parser.add_argument("-o", "--output", type=Path, help="Output JSON path (prints to stdout if omitted)")
    parser.add_argument("--record-ref", help="Canonical link/path for record_ref")
    args = parser.parse_args(argv)

    case = intake_markdown(args.record, record_ref=args.record_ref)
    payload = json.dumps(case, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
