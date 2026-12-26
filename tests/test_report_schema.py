"""Unit tests for M11-03 investigation report schema and consistency with agent/schema-investigate.json."""

import json
import sys
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.investigations import (  # noqa: E402
    INVESTIGATION_REPORT_SCHEMA,
    REPORT_CONFIDENCE_VALUES,
    validate_report_content,
)

AGENT_SCHEMA_PATH = ROOT / "agent" / "schema-investigate.json"


def _valid_report() -> dict:
    return {
        "rootCauseSummary": "Webhook secret mismatch caused 401s",
        "confidence": "High",
        "citations": [{"source": "loki", "ref": "ev-1"}],
        "anomalies": ["http_401_rate spike"],
        "timeline": [{"at": "2026-12-26T14:00:00Z", "event": "Secret rotated"}],
        "nextSteps": ["Sync webhook signing secret"],
    }


def test_confidence_enum_matches_agent_investigate_schema():
    agent_schema = json.loads(AGENT_SCHEMA_PATH.read_text(encoding="utf-8"))
    agent_conf = agent_schema["properties"]["confidence"]["enum"]
    assert tuple(c.title() for c in agent_conf) == REPORT_CONFIDENCE_VALUES
    assert tuple(INVESTIGATION_REPORT_SCHEMA["properties"]["confidence"]["enum"]) == REPORT_CONFIDENCE_VALUES


def test_report_schema_rejects_bad_confidence_and_missing_required_fields():
    validate_report_content(_valid_report())

    bad_conf = _valid_report()
    bad_conf["confidence"] = "VeryHigh"
    with pytest.raises(jsonschema.ValidationError):
        validate_report_content(bad_conf)

    for field in ("timeline", "nextSteps"):
        missing = _valid_report()
        del missing[field]
        with pytest.raises(jsonschema.ValidationError):
            validate_report_content(missing)
