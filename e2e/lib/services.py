"""HTTP clients for our own services: orders-sync, stand-in, connector."""
from datetime import datetime

import httpx

HAPPY_ORDER = [
    "channel_seen", "bot_joined", "agent_started", "root_cause_posted", "fix_proposed",
    "fix_approved", "fix_executed", "agent_resumed", "recovery_posted", "agent_finished",
]


def get_json(url: str, timeout: float = 10):
    resp = httpx.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def post(url: str, timeout: float = 15, **kwargs) -> httpx.Response:
    return httpx.post(url, timeout=timeout, **kwargs)


def healthy(url: str) -> tuple[bool, str]:
    try:
        resp = httpx.get(url, timeout=5)
        return resp.status_code == 200, f"HTTP {resp.status_code}"
    except Exception as e:  # noqa: BLE001
        return False, type(e).__name__


def to_epoch(ts) -> float | None:
    """Event and audit times may be epoch seconds, epoch ms, Slack ts, or ISO text."""
    if ts is None:
        return None
    try:
        value = float(ts)
        return value / 1000 if value > 1e12 else value
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class Events:
    """The connector event log of one incident."""

    def __init__(self, connector_url: str):
        self.url = connector_url + "/events"
        self.last: list[dict] = []

    def fetch(self, channel: str) -> list[dict]:
        data = get_json(f"{self.url}?channel={channel}")
        if isinstance(data, dict):
            data = data.get("events", [])
        self.last = data
        return data

    def first(self, channel: str, event_type: str) -> dict | None:
        for event in self.fetch(channel):
            if event.get("type") == event_type:
                return event
        return None


def find_investigate_result(events: list[dict]) -> dict | None:
    """Look in the event data for an object with a `root_cause` dict (the investigate result)."""

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("root_cause"), dict):
                return node
            for v in node.values():
                hit = walk(v)
                if hit:
                    return hit
        elif isinstance(node, list):
            for v in node:
                hit = walk(v)
                if hit:
                    return hit
        return None

    for event in events:
        hit = walk(event.get("data"))
        if hit:
            return hit
    return None
