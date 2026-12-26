"""Slack incident & alert channel settings, proactive findings cap, mentionless follow-ups, and alert progress (M11-08)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Callable

from api.errors import ApiError, ErrorCode
from api.investigations import InMemoryInvestigationRepository

VALID_CHANNEL_TYPES: tuple[str, ...] = ("incident", "alert", "change_event", "general")
IGNORED_SUBTYPES: frozenset[str] = frozenset(
    {"bot_message", "channel_join", "message_changed", "message_deleted"}
)
DEFAULT_PROACTIVE_MAX_FINDINGS = 3


def _default_max_findings() -> int:
    raw = os.environ.get("PROACTIVE_MAX_FINDINGS", "").strip()
    if not raw:
        return DEFAULT_PROACTIVE_MAX_FINDINGS
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_PROACTIVE_MAX_FINDINGS


class ChannelSettingsStore:
    """Org-scoped Slack channel settings with admin-only mutation for type and proactive flag."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], dict[str, Any]] = {}

    def get_settings(self, org_id: str, channel_id: str) -> dict[str, Any]:
        row = self._rows.get((org_id, channel_id))
        if row is not None:
            return dict(row)
        return {
            "org_id": org_id,
            "channel_id": channel_id,
            "type": "general",
            "proactive": False,
            "auto_investigate_filter": {},
            "updated_by": None,
            "updated_at": None,
        }

    def update_settings(
        self,
        org_id: str,
        channel_id: str,
        *,
        actor_role: str,
        actor_user_id: str,
        channel_type: str | None = None,
        proactive: bool | None = None,
        auto_investigate_filter: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if (channel_type is not None or proactive is not None) and actor_role != "admin":
            raise ApiError(
                ErrorCode.permission_denied,
                "Only admins may change Slack channel type or proactive mode.",
            )
        cur = self.get_settings(org_id, channel_id)
        if channel_type is not None:
            ct = channel_type.strip().lower()
            if ct not in VALID_CHANNEL_TYPES:
                raise ApiError(
                    ErrorCode.invalid_argument,
                    f"Invalid channel type {channel_type!r}; expected one of {', '.join(VALID_CHANNEL_TYPES)}.",
                )
            cur["type"] = ct
        if proactive is not None:
            cur["proactive"] = bool(proactive)
        if auto_investigate_filter is not None:
            cur["auto_investigate_filter"] = dict(auto_investigate_filter)
        cur["updated_by"] = actor_user_id
        cur["updated_at"] = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        self._rows[(org_id, channel_id)] = dict(cur)
        return dict(cur)


class ProactiveFindingsEmitter:
    """Posts timestamped, evidence-backed findings when proactive=true, capped at PROACTIVE_MAX_FINDINGS."""

    def __init__(self, *, max_findings: int | None = None) -> None:
        self.max_findings = max_findings if max_findings is not None else _default_max_findings()
        self._counts: dict[tuple[str, str], int] = {}

    def emit_finding(
        self,
        org_id: str,
        *,
        incident_id: str,
        channel_id: str,
        thread_ts: str,
        summary: str,
        evidence_timestamp: str,
        evidence_source: str,
        settings_store: ChannelSettingsStore,
        slack_client: Any,
    ) -> bool:
        settings = settings_store.get_settings(org_id, channel_id)
        if not settings["proactive"]:
            return False
        key = (org_id, incident_id)
        posted = self._counts.get(key, 0)
        if posted >= self.max_findings:
            return False
        text = f"[Finding {posted + 1}] {summary} (evidence: {evidence_source} @ {evidence_timestamp})"
        slack_client.chat_postMessage(channel=channel_id, thread_ts=thread_ts, text=text)
        self._counts[key] = posted + 1
        return True


def route_incident_thread_followup(
    org_id: str,
    event: dict[str, Any],
    *,
    settings_store: ChannelSettingsStore,
    investigation_threads: set[tuple[str, str]],
    slack_client: Any,
    followup_runner: Callable[[dict[str, Any]], str],
) -> bool:
    """Answer mentionless thread follow-ups in proactive incident channels, ignoring bots & subtypes (REQ-INT-153)."""
    if event.get("bot_id") or event.get("subtype") in IGNORED_SUBTYPES or event.get("subtype"):
        return False
    channel_id = str(event.get("channel") or "")
    thread_ts = str(event.get("thread_ts") or "")
    msg_ts = str(event.get("ts") or "")
    if not channel_id or not thread_ts or thread_ts == msg_ts:
        return False
    settings = settings_store.get_settings(org_id, channel_id)
    if settings["type"] != "incident" or not settings["proactive"]:
        return False
    if (channel_id, thread_ts) not in investigation_threads:
        return False
    answer = followup_runner(event)
    slack_client.chat_postMessage(channel=channel_id, thread_ts=thread_ts, text=answer)
    return True


def _matches_investigate_filter(alert_payload: dict[str, Any], flt: dict[str, Any]) -> bool:
    if not flt or str(flt.get("action") or "").lower() != "investigate":
        return False
    req_labels = flt.get("labels") or {}
    actual_labels = alert_payload.get("labels") or {}
    for k, v in req_labels.items():
        if actual_labels.get(k) != v:
            return False
    req_name = flt.get("alertname")
    if req_name and alert_payload.get("alertname") != req_name:
        return False
    return True


def handle_alert_channel_message(
    org_id: str,
    *,
    channel_id: str,
    message_ts: str,
    alert_payload: dict[str, Any],
    settings_store: ChannelSettingsStore,
    investigation_repo: InMemoryInvestigationRepository,
    slack_client: Any,
) -> dict[str, Any] | None:
    """Post progress then investigation link in alert-type channels for matching alerts (REQ-INT-150)."""
    settings = settings_store.get_settings(org_id, channel_id)
    if settings["type"] != "alert":
        return None
    if not _matches_investigate_filter(alert_payload, settings["auto_investigate_filter"]):
        return None

    slack_client.chat_postMessage(channel=channel_id, thread_ts=message_ts, text="Investigating...")
    started = investigation_repo.start_investigation(
        org_id,
        source=alert_payload.get("summary") or alert_payload.get("alertname") or "Alert investigation",
        alert_id=None,
        labels=dict(alert_payload.get("labels") or {}),
    )
    slack_client.chat_postMessage(
        channel=channel_id,
        thread_ts=message_ts,
        text=f"Investigation complete: {started['canvasUrl']}",
    )
    return started
