"""Unit tests for M13-02 eval case schema, approval rules, intake redaction, and oracle parity."""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.intake import intake_markdown  # noqa: E402
from evals.lib.cases import (  # noqa: E402
    DEFAULT_CASES_DIR,
    CaseValidationError,
    load_cases,
    load_schema,
    validate_case,
)


def _load_oracle_kinds():
    """Read-only import of the locked oracle `e2e/lib/scenarios.py`."""
    spec = importlib.util.spec_from_file_location("e2e_scenarios_oracle", ROOT / "e2e" / "lib" / "scenarios.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.KINDS


def test_schema_exists_and_all_cases_valid() -> None:
    schema = load_schema()
    assert schema["title"] == "Cinipal Eval Case"
    cases = load_cases(DEFAULT_CASES_DIR)
    assert len(cases) >= 7
    approved = load_cases(DEFAULT_CASES_DIR, approved_only=True)
    assert len(approved) == len(cases)


def test_approval_rules_reject_missing_reviewers_or_unredacted() -> None:
    valid = load_cases(DEFAULT_CASES_DIR)[0]

    # Approved case with < 2 reviewers fails to load.
    one_rev = copy.deepcopy(valid)
    one_rev["reviewers"] = [one_rev["reviewers"][0]]
    with pytest.raises(CaseValidationError, match="at least two reviewers"):
        validate_case(one_rev)

    # Approved case with redaction_checked=False fails.
    unredacted = copy.deepcopy(valid)
    unredacted["redaction_checked"] = False
    with pytest.raises(CaseValidationError, match="redaction_checked"):
        validate_case(unredacted)

    # Draft case with 0 reviewers is allowed if record_ref is present.
    draft = copy.deepcopy(valid)
    draft["status"] = "draft"
    draft["reviewers"] = []
    assert validate_case(draft)["status"] == "draft"


def test_missing_record_ref_fails_for_any_status() -> None:
    valid = load_cases(DEFAULT_CASES_DIR)[0]
    for status in ("draft", "approved"):
        bad = copy.deepcopy(valid)
        bad["status"] = status
        bad["record_ref"] = ""
        with pytest.raises(CaseValidationError, match="record_ref"):
            validate_case(bad)


def test_intake_produces_redacted_draft_case() -> None:
    fixture = ROOT / "tests" / "fixtures" / "incident-record.md"
    case = intake_markdown(fixture, record_ref="docs/postmortems/2026-12-20.md")
    assert case["status"] == "draft"
    assert case["redaction_checked"] is True
    assert case["source"] == "production-incident"
    assert case["record_ref"] == "docs/postmortems/2026-12-20.md"
    assert case["reference"]["root_cause"]["component"] == "database"
    assert case["fix"] == {"action": "restart_worker_pool", "params": {}}

    # Secrets in the incident record must be redacted before writing.
    serialized = str(case)
    assert "sk-ant-secret" not in serialized
    assert "xoxb-12345" not in serialized
    assert "[redacted]" in serialized


def test_every_synthetic_demo_kind_matches_oracle() -> None:
    oracle = _load_oracle_kinds()
    cases_by_id = {c["id"]: c for c in load_cases(DEFAULT_CASES_DIR, approved_only=True)}

    for kind_id, spec in oracle.items():
        assert kind_id in cases_by_id, f"Missing eval case for synthetic demo kind {kind_id!r}"
        case = cases_by_id[kind_id]
        assert case["source"] == "synthetic-demo"
        assert case["alert"]["rule_name"] == spec.alert
        rc = case["reference"]["root_cause"]
        assert rc["component"] == spec.component
        assert rc["trigger"] == spec.trigger
        if spec.fix_action is None:
            assert case["fix"] is None
        else:
            assert case["fix"] is not None
            assert case["fix"]["action"] == spec.fix_action
