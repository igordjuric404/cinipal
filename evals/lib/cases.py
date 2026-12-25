"""Eval case loader and validator (M13-02)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

EVALS_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = EVALS_ROOT / "schema" / "case.schema.json"
DEFAULT_CASES_DIR = EVALS_ROOT / "cases"

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_REQUIRED_TOP_LEVEL = (
    "id",
    "source",
    "alert",
    "window",
    "reference",
    "fix",
    "record_ref",
    "reviewers",
    "status",
    "redaction_checked",
)


class CaseValidationError(ValueError):
    """Raised when an eval case violates schema or approval rules."""


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_case(case: dict[str, Any]) -> dict[str, Any]:
    """Validate an eval case dict against `case.schema.json` and M13-02 approval rules."""
    if not isinstance(case, dict):
        raise CaseValidationError("Eval case must be a JSON object")

    missing = [k for k in _REQUIRED_TOP_LEVEL if k not in case]
    if missing:
        raise CaseValidationError(f"Missing required field(s): {', '.join(missing)}")

    extra = set(case.keys()) - set(_REQUIRED_TOP_LEVEL)
    if extra:
        raise CaseValidationError(f"Unexpected field(s): {', '.join(sorted(extra))}")

    cid = case["id"]
    if not isinstance(cid, str) or not _ID_RE.match(cid):
        raise CaseValidationError(f"Invalid case id: {cid!r}")

    if case["source"] not in ("synthetic-demo", "production-incident"):
        raise CaseValidationError(f"Invalid source: {case['source']!r}")

    # record_ref is mandatory regardless of status.
    record_ref = case["record_ref"]
    if not isinstance(record_ref, str) or not record_ref.strip():
        raise CaseValidationError("Case must include a non-empty record_ref")

    # Alert block
    alert = case["alert"]
    if not isinstance(alert, dict):
        raise CaseValidationError("alert must be an object")
    if not isinstance(alert.get("rule_name"), str) or not alert["rule_name"].strip():
        raise CaseValidationError("alert.rule_name must be a non-empty string")
    if not isinstance(alert.get("labels"), dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in alert["labels"].items()
    ):
        raise CaseValidationError("alert.labels must be a string->string map")
    if not isinstance(alert.get("fired_at"), str) or not alert["fired_at"].strip():
        raise CaseValidationError("alert.fired_at must be a non-empty string")

    # Window block
    window = case["window"]
    if not isinstance(window, dict) or not isinstance(window.get("start"), str) or not isinstance(window.get("end"), str):
        raise CaseValidationError("window must have string start and end")

    # Reference root_cause + causal chain
    ref = case["reference"]
    if not isinstance(ref, dict):
        raise CaseValidationError("reference must be an object")
    rc = ref.get("root_cause")
    if not isinstance(rc, dict):
        raise CaseValidationError("reference.root_cause must be an object")
    if not isinstance(rc.get("component"), str) or not rc["component"].strip():
        raise CaseValidationError("reference.root_cause.component must be a non-empty string")
    if rc.get("trigger") is not None and not isinstance(rc.get("trigger"), str):
        raise CaseValidationError("reference.root_cause.trigger must be a string or null")
    if not isinstance(rc.get("summary"), str) or not rc["summary"].strip():
        raise CaseValidationError("reference.root_cause.summary must be a non-empty string")

    chain = ref.get("chain")
    if not isinstance(chain, list) or not chain:
        raise CaseValidationError("reference.chain must be a non-empty list")
    for idx, link in enumerate(chain):
        if (
            not isinstance(link, dict)
            or not isinstance(link.get("claim"), str)
            or not link["claim"].strip()
            or not isinstance(link.get("evidence_ref"), str)
            or not link["evidence_ref"].strip()
        ):
            raise CaseValidationError(f"reference.chain[{idx}] must have non-empty claim and evidence_ref")

    # Fix block
    fix = case["fix"]
    if fix is not None:
        if not isinstance(fix, dict) or not isinstance(fix.get("action"), str) or not fix["action"].strip():
            raise CaseValidationError("fix must be null or an object with non-empty action")
        if not isinstance(fix.get("params"), dict):
            raise CaseValidationError("fix.params must be an object")

    # Reviewers
    reviewers = case["reviewers"]
    if not isinstance(reviewers, list):
        raise CaseValidationError("reviewers must be a list")
    for idx, rev in enumerate(reviewers):
        if (
            not isinstance(rev, dict)
            or not isinstance(rev.get("name"), str)
            or not rev["name"].strip()
            or not isinstance(rev.get("role"), str)
            or not rev["role"].strip()
        ):
            raise CaseValidationError(f"reviewers[{idx}] must have non-empty name and role")

    status = case["status"]
    if status not in ("draft", "approved"):
        raise CaseValidationError(f"Invalid status: {status!r}")

    if not isinstance(case["redaction_checked"], bool):
        raise CaseValidationError("redaction_checked must be a boolean")

    # Approval rules: approved cases require >= 2 reviewers, record_ref, and redaction_checked == True.
    if status == "approved":
        if len(reviewers) < 2:
            raise CaseValidationError(f"Approved case {cid!r} requires at least two reviewers (got {len(reviewers)})")
        if not case["redaction_checked"]:
            raise CaseValidationError(f"Approved case {cid!r} requires redaction_checked=true")

    return case


def load_case(path: Path) -> dict[str, Any]:
    """Load and validate a single eval case file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_case(data)


def load_cases(cases_dir: Path = DEFAULT_CASES_DIR, *, approved_only: bool = False) -> list[dict[str, Any]]:
    """Load and validate all eval case JSON files in `cases_dir`."""
    results: list[dict[str, Any]] = []
    for p in sorted(Path(cases_dir).glob("*.json")):
        c = load_case(p)
        if approved_only and c["status"] != "approved":
            continue
        results.append(c)
    return results
