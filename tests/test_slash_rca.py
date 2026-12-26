"""Unit tests for M11-07 Slack /rca manifest entry, alert-thread detection, dedupe, and ephemeral help."""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from connector.app.slack_rca import RCA_OUTSIDE_ALERT_HELP, handle_slash_rca  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"


class _FakeSlack:
    def __init__(self) -> None:
        self.posted: list[dict] = []

    def chat_postMessage(self, **kwargs):
        self.posted.append(kwargs)
        return {"ok": True}


def test_manifest_lists_rca_command():
    manifest = yaml.safe_load((ROOT / "slack" / "cinipal.manifest.yaml").read_text(encoding="utf-8"))
    commands = [c["command"] for c in manifest["features"]["slash_commands"]]
    assert "/rca" in commands


def test_slash_rca_in_alert_thread_dedupes_and_outside_returns_ephemeral_help():
    repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")
    repo.register_alert(ORG_ID, "alert-99", name="OrdersSyncErrors", labels={"service": "orders"})
    alerts_by_thread = {("C-ALERTS", "1700.1"): {"id": "alert-99", "name": "OrdersSyncErrors"}}
    active: dict[tuple[str, str], dict] = {}
    slack = _FakeSlack()

    # Outside an alert thread -> ephemeral help and ZERO investigations created.
    outside = handle_slash_rca(
        ORG_ID,
        channel_id="C-GENERAL",
        thread_ts="1600.1",
        alerts_by_thread=alerts_by_thread,
        investigation_repo=repo,
        active_by_thread=active,
        slack_client=slack,
    )
    assert outside["response_type"] == "ephemeral"
    assert outside["text"] == RCA_OUTSIDE_ALERT_HELP
    assert outside["investigation_id"] is None
    assert len(repo.enqueued_jobs) == 0

    # Inside an alert thread -> creates ONE investigation and replies in-thread with link.
    r1 = handle_slash_rca(
        ORG_ID,
        channel_id="C-ALERTS",
        thread_ts="1700.1",
        alerts_by_thread=alerts_by_thread,
        investigation_repo=repo,
        active_by_thread=active,
        slack_client=slack,
    )
    assert r1["deduped"] is False
    assert len(repo.enqueued_jobs) == 1
    assert r1["canvasUrl"] in slack.posted[0]["text"]

    # Second /rca in the same alert thread -> returns existing running investigation (no duplicate).
    r2 = handle_slash_rca(
        ORG_ID,
        channel_id="C-ALERTS",
        thread_ts="1700.1",
        alerts_by_thread=alerts_by_thread,
        investigation_repo=repo,
        active_by_thread=active,
        slack_client=slack,
    )
    assert r2["deduped"] is True
    assert r2["investigation_id"] == r1["investigation_id"]
    assert len(repo.enqueued_jobs) == 1
