"""Requester identity carried into every agent turn (M03-12).

A turn input uses a small JSON object rather than a bare user id. Exactly one of
``person_id`` and ``api_key_owner_id`` is set for a human-initiated turn; neither is
set for an automatic investigation. For an unconfirmed Slack account ``person_id``
is the Slack user id and ``identity_confirmed`` is false, as decided for D9.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

REQUESTER_SOURCES = frozenset({"slack", "auto", "api", "mcp"})
ACTING_AS_VALUES = frozenset({"person", "connector"})
CONNECTOR_ACTING_AS = "connector"
PERSON_ACTING_AS = "person"

# Slack user ids are uppercase workspace ids (U... or W...). Test doubles often
# add underscores, so this heuristic keeps both them and legacy raw Slack ids unconfirmed.
_SLACK_USER_ID_RE = re.compile(r"^[UW][A-Z0-9_]{2,}$")


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def looks_like_slack_user_id(value: Any) -> bool:
    """True for a raw Slack user id, not for an org person id or test person id."""
    text = _clean(value)
    return bool(text and _SLACK_USER_ID_RE.fullmatch(text))


def validate_requester(value: Mapping[str, Any]) -> dict[str, Any]:
    """Return the canonical JSON form of a requester object, or raise ValueError."""
    if not isinstance(value, Mapping):
        raise ValueError("requester must be an object")
    source = _clean(value.get("source"))
    if source not in REQUESTER_SOURCES:
        raise ValueError(f"invalid requester source: {source!r}")
    person_id = _clean(value.get("person_id"))
    api_key_owner_id = _clean(value.get("api_key_owner_id"))
    if person_id and api_key_owner_id:
        raise ValueError("requester cannot have both person_id and api_key_owner_id")
    if source == "auto" and (person_id or api_key_owner_id):
        raise ValueError("an auto requester has no person identity")
    if source in ("api", "mcp") and not api_key_owner_id:
        raise ValueError(f"a {source} requester requires api_key_owner_id")
    if source == "slack" and not person_id:
        raise ValueError("a slack requester requires person_id")
    acting_as = _clean(value.get("acting_as")) or (
        CONNECTOR_ACTING_AS if source == "auto" else PERSON_ACTING_AS
    )
    if acting_as not in ACTING_AS_VALUES:
        raise ValueError(f"invalid requester acting_as: {acting_as!r}")
    expected_actor = CONNECTOR_ACTING_AS if source == "auto" else PERSON_ACTING_AS
    if acting_as != expected_actor:
        raise ValueError(f"a {source} requester acts as {expected_actor}, not {acting_as!r}")
    confirmed = value.get("identity_confirmed", False)
    if not isinstance(confirmed, bool):
        raise ValueError("requester identity_confirmed must be a boolean")
    out: dict[str, Any] = {
        "person_id": person_id,
        "api_key_owner_id": api_key_owner_id,
        "source": source,
        "identity_confirmed": confirmed,
        "acting_as": acting_as,
    }
    slack_user_id = _clean(value.get("slack_user_id"))
    if slack_user_id:
        out["slack_user_id"] = slack_user_id
    return out


def slack_requester(
    slack_user_id: str,
    *,
    person_id: str | None = None,
    identity_confirmed: bool | None = None,
) -> dict[str, Any]:
    """The requester of a chat-originated turn.

    ``person_id`` is the M04 person row when the Slack account is confirmed. When it
    is absent or explicitly unconfirmed, the Slack id itself remains the requester id.
    """
    slack_id = _clean(slack_user_id)
    resolved_person_id = _clean(person_id)
    confirmed = bool(resolved_person_id) if identity_confirmed is None else bool(identity_confirmed)
    if confirmed and not resolved_person_id:
        raise ValueError("a confirmed slack requester requires person_id")
    if not slack_id and not resolved_person_id:
        raise ValueError("slack_user_id is required")
    return validate_requester({
        "person_id": resolved_person_id if confirmed else slack_id,
        "source": "slack",
        "identity_confirmed": confirmed,
        "acting_as": PERSON_ACTING_AS,
        "slack_user_id": slack_id,
    })


def auto_requester() -> dict[str, Any]:
    """No person requested an automatic investigation; the connector is the actor."""
    return validate_requester({
        "person_id": None,
        "api_key_owner_id": None,
        "source": "auto",
        "identity_confirmed": False,
        "acting_as": CONNECTOR_ACTING_AS,
    })


def api_key_requester(owner_user_id: str, *, source: str = "api") -> dict[str, Any]:
    """The requester of an API- or MCP-originated turn: the owner of the key."""
    owner = _clean(owner_user_id)
    if not owner:
        raise ValueError("api key owner is required")
    if source not in ("api", "mcp"):
        raise ValueError(f"invalid api-key requester source: {source!r}")
    return validate_requester({
        "person_id": None,
        "api_key_owner_id": owner,
        "source": source,
        "identity_confirmed": True,
        "acting_as": PERSON_ACTING_AS,
    })


def requester_id(requester: Mapping[str, Any] | None) -> str | None:
    """The scalar person/key-owner id used in approval and action-history rows."""
    if not isinstance(requester, Mapping):
        return None
    return _clean(requester.get("person_id")) or _clean(requester.get("api_key_owner_id"))


def requester_for_investigation(investigation: Mapping[str, Any] | None) -> dict[str, Any]:
    """Derive the requester of a durable investigation row.

    Auto class always wins over origin: alert webhooks may arrive through the API, but
    their investigations are still automatic and have no person requester.
    """
    inv = investigation or {}
    if not isinstance(inv, Mapping) or inv.get("trigger_class") != "human":
        return auto_requester()

    identity = _clean(inv.get("starter_id")) or _clean(inv.get("owner_id"))
    origin = _clean(inv.get("origin")) or "slack"
    trigger_source = _clean(inv.get("trigger_source")) or ""
    if origin in ("api", "mcp", "web") or trigger_source == "api_user":
        # The M03 source taxonomy has no 'web'; browser/API control-plane starts use
        # the API surface. The owner id is the same person id either way.
        if identity:
            return api_key_requester(identity, source="mcp" if origin == "mcp" else "api")
        return auto_requester()

    if not identity:
        return auto_requester()
    confirmed = not looks_like_slack_user_id(identity)
    return validate_requester({
        "person_id": identity,
        "api_key_owner_id": None,
        "source": "slack",
        "identity_confirmed": confirmed,
        "acting_as": PERSON_ACTING_AS,
        "slack_user_id": identity if looks_like_slack_user_id(identity) else None,
    })


def ensure_input_requester(input_obj: dict[str, Any], investigation: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Validate or fill ``input_obj['requester']`` in place and return the object."""
    existing = input_obj.get("requester")
    requester = validate_requester(existing) if existing is not None else requester_for_investigation(investigation)
    input_obj["requester"] = requester
    return requester
