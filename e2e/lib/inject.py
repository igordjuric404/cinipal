"""Payloads for the connector test hook `POST /test/slack-action` (on only with E2E_TEST_HOOKS=1).

The hook passes the body to `app.dispatch(BoltRequest(mode="socket_mode", body=payload))`,
so each builder returns the Socket Mode payload that Slack would send.
Real Slack delivery is always tried first by the tests; these are the fallback.
"""
import copy
import json
import secrets
import time
import uuid

from .config import FIXTURE_CLICK, env, service_urls
from .services import post
from .slack import buttons

last_response: dict = {}


def post_hook(payload: dict) -> int:
    """POST the payload to the connector test hook. Returns the HTTP status."""
    resp = post(service_urls()["connector"] + "/test/slack-action", json=payload, timeout=30)
    last_response.clear()
    last_response.update({"status": resp.status_code, "body": resp.text[:500], "type": payload.get("type")})
    return resp.status_code


def block_action(message: dict, channel_id: str, action_id: str, value: str, user_id: str, user_name: str,
                 team_id: str = "", channel_name: str = "") -> dict:
    """A `block_actions` click on a button of `message` (same shape as HappyPath.build_click)."""
    btn = next((b for b in buttons(message) if b.get("action_id") == action_id), {})
    base = json.loads(FIXTURE_CLICK.read_text()) if FIXTURE_CLICK.is_file() else {}
    payload = copy.deepcopy(base)
    msg = {k: v for k, v in message.items() if not k.startswith("_")}
    payload.update({
        "type": "block_actions",
        "team": {**(base.get("team") or {}), "id": team_id, "domain": env("SLACK_TEAM_DOMAIN")},
        "user": {**(base.get("user") or {}), "id": user_id, "username": user_name, "name": user_name, "team_id": team_id},
        "api_app_id": msg.get("app_id") or (msg.get("bot_profile") or {}).get("app_id") or base.get("api_app_id"),
        "token": "e2e-test-hook",
        "trigger_id": base.get("trigger_id") or "0000000000.0000000000.e2e",
        "response_url": "https://hooks.slack.com/actions/e2e-unused",
        "container": {"type": "message", "message_ts": msg.get("ts"), "channel_id": channel_id, "is_ephemeral": False},
        "channel": {"id": channel_id, "name": channel_name},
        "message": msg,
        "actions": [{
            "type": "button", "action_id": action_id, "block_id": btn.get("_block_id") or "",
            "value": value, "action_ts": f"{time.time():.6f}",
            "text": btn.get("text") or {"type": "plain_text", "text": action_id},
        }],
        "state": {"values": {}},
    })
    return payload


def app_mention_event(channel_id: str, ts: str, text: str, user_id: str, team_id: str, api_app_id: str = "") -> dict:
    """A full Events API body (`event_callback`) with an `app_mention` event."""
    return {
        "token": "e2e-test-hook",
        "team_id": team_id,
        "api_app_id": api_app_id,
        "event": {
            "type": "app_mention",
            "user": user_id,
            "text": text,
            "ts": ts,
            "channel": channel_id,
            "event_ts": ts,
            "team": team_id,
            "client_msg_id": str(uuid.uuid4()),
        },
        "type": "event_callback",
        "event_id": "Ev" + secrets.token_hex(5).upper(),
        "event_time": int(time.time()),
        "event_context": "e2e-" + secrets.token_hex(8),
        "is_ext_shared_channel": False,
    }


def _input_blocks(values: dict) -> list[dict]:
    blocks = []
    for block_id, actions in (values or {}).items():
        for action_id, state in (actions or {}).items():
            element = {"type": (state or {}).get("type") or "plain_text_input", "action_id": action_id}
            if element["type"] == "plain_text_input":
                element["multiline"] = True
            blocks.append({"type": "input", "block_id": block_id,
                           "label": {"type": "plain_text", "text": block_id}, "element": element})
    return blocks


def view_submission(callback_id: str, private_metadata: str, values: dict, user_id: str, user_name: str,
                    team_id: str) -> dict:
    """A `view_submission` of a modal. `values` is the `view.state.values` dict."""
    view_id = "V" + secrets.token_hex(5).upper()
    return {
        "type": "view_submission",
        "team": {"id": team_id, "domain": env("SLACK_TEAM_DOMAIN")},
        "user": {"id": user_id, "username": user_name, "name": user_name, "team_id": team_id},
        "api_app_id": "",
        "token": "e2e-test-hook",
        "trigger_id": "0000000000.0000000000.e2e",
        "view": {
            "id": view_id,
            "team_id": team_id,
            "type": "modal",
            "callback_id": callback_id,
            "private_metadata": private_metadata,
            "title": {"type": "plain_text", "text": "Edit"},
            "blocks": _input_blocks(values),
            "state": {"values": copy.deepcopy(values)},
            "hash": f"{int(time.time())}.{secrets.token_hex(4)}",
            "root_view_id": view_id,
            "previous_view_id": None,
            "external_id": "",
            "app_id": "",
            "bot_id": "",
        },
        "response_urls": [],
        "is_enterprise_install": False,
        "enterprise": None,
    }
