"""Unit tests for M11-10 MCP investigation tools: mode, wait_seconds, no dedupe, follow-up, ui_url."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.errors import ApiError, ErrorCode  # noqa: E402
from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from api.mcp.investigation_tools import DEFAULT_WAIT_CAP_SECONDS, McpInvestigationService  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
T0 = datetime(2026, 12, 26, 19, 0, 0, tzinfo=timezone.utc)


def _sample_report() -> dict:
    return {
        "rootCauseSummary": "Connection pool exhausted",
        "confidence": "High",
        "citations": [{"source": "prometheus", "query": "pg_pool_active"}],
        "anomalies": ["pg_pool_wait_ms > 500"],
        "timeline": [{"at": "2026-12-26T18:55:00Z", "event": "Deploy v42"}],
        "nextSteps": ["Increase pool limit"],
    }


def test_mode_defaults_to_lightning_no_dedupe_billable_and_ui_url():
    repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")
    svc = McpInvestigationService(repo)

    r1 = svc.investigate(ORG_ID, caller_key_id="key-a", source="Checkout 500s")
    r2 = svc.investigate(ORG_ID, caller_key_id="key-a", source="Checkout 500s", mode="default")

    assert r1["canvasId"] != r2["canvasId"]
    assert r1["depth"] == "lightning"
    assert r2["depth"] == "default"
    assert svc.runs[r1["canvasId"]]["billable"] is True
    assert svc.runs[r2["canvasId"]]["billable"] is True
    assert r1["ui_url"] == f"https://app.cinipal.test/investigations/{r1['canvasId']}"
    assert r2["ui_url"] == f"https://app.cinipal.test/investigations/{r2['canvasId']}"


def test_wait_seconds_completing_vs_running_and_cap_rejection():
    repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")

    # Completes within wait_seconds -> returns report.
    def _complete_fast(canvas_id: str, _ws: int) -> None:
        repo.complete_investigation(
            ORG_ID,
            canvas_id,
            report_content=_sample_report(),
            finished_at=T0 + timedelta(seconds=5),
        )

    fast_svc = McpInvestigationService(repo, wait_hook=_complete_fast)
    done = fast_svc.investigate(ORG_ID, caller_key_id="key-a", source="Fast inc", wait_seconds=10)
    assert done["isComplete"] is True
    assert done["reports"][0]["versions"][0]["content"]["confidence"] == "High"
    assert done["ui_url"].endswith(f"/investigations/{done['canvasId']}")

    # Does not complete within wait_seconds -> returns session_id + status running.
    slow_svc = McpInvestigationService(repo, wait_hook=lambda _cid, _ws: None)
    pending = slow_svc.investigate(ORG_ID, caller_key_id="key-a", source="Slow inc", wait_seconds=10)
    assert pending["isComplete"] is False
    assert pending["status"] == "running"
    assert pending["session_id"]
    assert pending["ui_url"].endswith(f"/investigations/{pending['canvasId']}")

    # wait_seconds above cap -> invalid_argument.
    with pytest.raises(ApiError) as exc:
        slow_svc.investigate(
            ORG_ID,
            caller_key_id="key-a",
            source="Over cap",
            wait_seconds=DEFAULT_WAIT_CAP_SECONDS + 1,
        )
    assert exc.value.code == ErrorCode.invalid_argument


def test_followup_ownership_and_get_investigation_waiting_by_session_id():
    repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")
    svc = McpInvestigationService(repo)

    started = svc.investigate(ORG_ID, caller_key_id="key-owner", source="Initial alert")
    sid = started["session_id"]
    cid = started["canvasId"]

    # Another key attempting follow-up -> permission_denied.
    with pytest.raises(ApiError) as exc:
        svc.investigate(ORG_ID, caller_key_id="key-other", source="Steer", follow_up_session_id=sid)
    assert exc.value.code == ErrorCode.permission_denied

    # Owner follow-up resumes the exact same agent_session_id.
    resumed = svc.investigate(ORG_ID, caller_key_id="key-owner", source="Check Redis too", follow_up_session_id=sid)
    assert resumed["agent_session_id"] == started["agent_session_id"]
    assert resumed["ui_url"].endswith(f"/investigations/{cid}")

    # get_investigation with wait_seconds waits until fake run completes and returns final report by session_id.
    svc.wait_hook = lambda inv_id, _ws: repo.complete_investigation(
        ORG_ID,
        inv_id,
        report_content=_sample_report(),
        finished_at=T0 + timedelta(seconds=12),
    )
    fetched = svc.read_investigation(ORG_ID, identifier=sid, wait_seconds=10)
    assert fetched["isComplete"] is True
    assert fetched["reports"][0]["versions"][0]["content"]["rootCauseSummary"] == "Connection pool exhausted"
    assert fetched["ui_url"].endswith(f"/investigations/{cid}")
