"""Grafana alert state, read as an anonymous Viewer.

We use the Prometheus-style rules list of Grafana-managed rules:
GET /api/prometheus/grafana/api/v1/rules
Each rule has `name` and `state` (`inactive`, `pending`, `firing`, newer
versions also `recovering`). The Grafana UI uses this endpoint for the alert
list, and Viewers can read rules in folders they can see.
"""
import time

import httpx

RULES_PATH = "/api/prometheus/grafana/api/v1/rules"


class AlertWatch:
    """Reads the state of one rule and keeps every sample for the evidence."""

    def __init__(self, grafana_url: str, rule_name: str):
        self.url = grafana_url + RULES_PATH
        self.rule_name = rule_name
        self.samples: list[dict] = []

    def state(self) -> str | None:
        """Return 'firing', 'pending', 'normal', another state, or None when the rule is missing."""
        sample = {"t": time.time(), "state": None}
        try:
            resp = httpx.get(self.url, timeout=10)
            sample["http_status"] = resp.status_code
            resp.raise_for_status()
            groups = resp.json().get("data", {}).get("groups", [])
        except Exception as e:  # noqa: BLE001 - evidence keeps the reason
            sample["error"] = str(e)[:300]
            self.samples.append(sample)
            return None
        for group in groups:
            for rule in group.get("rules", []):
                if rule.get("name") == self.rule_name:
                    raw = (rule.get("state") or "").lower()
                    state = "normal" if raw in ("inactive", "normal", "ok") else raw
                    sample.update(state=state, raw_state=raw, health=rule.get("health"),
                                  active_alerts=len(rule.get("alerts") or []))
                    self.samples.append(sample)
                    return state
        sample["error"] = f"rule {self.rule_name} not found"
        self.samples.append(sample)
        return None
