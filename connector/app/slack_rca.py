"""Slack /rca slash command handler for on-demand alert-thread investigations (M11-07, REQ-SLK-005)."""

from __future__ import annotations

from typing import Any

from api.investigations import InMemoryInvestigationRepository

RCA_OUTSIDE_ALERT_HELP = (
    "Run `/rca` inside an alert thread to start an on-demand root-cause investigation. "
    "Outside an alert thread, mention `@cinipal investigate <problem>` instead."
)


def handle_slash_rca(
    org_id: str,
    *,
    channel_id: str,
    thread_ts: str | None,
    alerts_by_thread: dict[tuple[str, str], dict[str, Any]],
    investigation_repo: InMemoryInvestigationRepository,
    active_by_thread: dict[tuple[str, str], dict[str, Any]],
    slack_client: Any,
) -> dict[str, Any]:
    """Start (or reuse) an investigation when /rca is invoked inside an alert thread."""
    key = (channel_id, thread_ts or "")
    alert = alerts_by_thread.get(key) if thread_ts else None
    if alert is None:
        return {
            "response_type": "ephemeral",
            "text": RCA_OUTSIDE_ALERT_HELP,
            "investigation_id": None,
        }

    existing = active_by_thread.get(key)
    if existing is not None:
        reply_text = f"Investigation already running for this alert: {existing['canvasUrl']}"
        slack_client.chat_postMessage(channel=channel_id, thread_ts=thread_ts, text=reply_text)
        return {
            "response_type": "in_channel",
            "text": reply_text,
            "investigation_id": existing["canvasId"],
            "canvasUrl": existing["canvasUrl"],
            "deduped": True,
        }

    started = investigation_repo.start_investigation(
        org_id,
        source=None,
        alert_id=str(alert["id"]),
        labels={"channel_id": channel_id, "thread_ts": str(thread_ts)},
    )
    active_by_thread[key] = started
    reply_text = f"Started root-cause investigation: {started['canvasUrl']}"
    slack_client.chat_postMessage(channel=channel_id, thread_ts=thread_ts, text=reply_text)
    return {
        "response_type": "in_channel",
        "text": reply_text,
        "investigation_id": started["canvasId"],
        "canvasUrl": started["canvasUrl"],
        "deduped": False,
    }
