"""Agent and approver identity helpers for approved and denied actions (M11-02, REQ-GOV-201)."""

from __future__ import annotations

from typing import Any

DEFAULT_AGENT_IDENTITY = "cinipal-agent"


def resolve_agent_identity(org_agent_id: str | None = None) -> str:
    cleaned = (org_agent_id or "").strip()
    return cleaned or DEFAULT_AGENT_IDENTITY


def build_action_identity(
    *,
    decision: str,
    approver_user_id: str | None = None,
    org_agent_id: str | None = None,
) -> dict[str, Any]:
    """Return identity fields to attach to an action / audit record.

    Approved actions must carry non-null ``proposed_by_agent`` and ``approved_by_user_id``.
    Denied actions record ``proposed_by_agent`` and keep ``approved_by_user_id`` as ``None``.
    """
    agent_id = resolve_agent_identity(org_agent_id)
    if decision == "approved":
        approver = (approver_user_id or "").strip()
        if not approver:
            raise ValueError("approved actions require a non-empty approved_by_user_id")
        return {
            "proposed_by_agent": agent_id,
            "approved_by_user_id": approver,
        }
    return {
        "proposed_by_agent": agent_id,
        "approved_by_user_id": None,
    }
