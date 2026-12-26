"""Live M10-04 check in a dedicated test Slack workspace with the real agent.

Run with the demo stack up and a human authorized to approve memory proposals:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/memory_check.py

This resets the demo faults, archives old test incidents, and leaves one approved
memory in the test KB. Do not approve the fix in either incident.
"""

import sys

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.incident import EnvNotReady, firing_alerts, prepare  # noqa: E402

FAULT = "stale-price-import"


def start_incident() -> dict:
    existing = {row["channel_id"] for row in H.standin_incidents()}
    H.start_fault(FAULT, {}).raise_for_status()
    incident = H.wait_for(
        lambda: next((row for row in H.standin_incidents() if row["channel_id"] not in existing), None),
        180,
    )
    if not incident:
        raise RuntimeError("no new incident channel")
    return incident


def main() -> int:
    try:
        ctx = prepare(require_hooks=False)
    except EnvNotReady as exc:
        print(f"environment not ready: {exc}", file=sys.stderr)
        return 2
    try:
        first = start_incident()
        channel = first["channel_id"]
        proposal = H.wait_for(
            lambda: next((
                row["data"] for row in H.connector_events(channel)
                if row["type"] == "knowledge_proposal_created"
                and row["data"].get("kind") == "memory" and row["data"].get("message_ts")
            ), None),
            600,
        )
        if not proposal:
            raise RuntimeError("first investigation did not produce a Slack memory card")
        message_ts = proposal["message_ts"].replace(".", "")
        print(f"Approve the memory (not the fix): https://app.slack.com/archives/{channel}/p{message_ts}", flush=True)

        def published():
            return any(
                row["type"] == "knowledge_proposal_published"
                and row["data"].get("proposal_id") == proposal["proposal_id"]
                for row in H.connector_events(channel)
            )

        if not H.wait_for(published, 300):
            raise RuntimeError("memory was not approved and published within five minutes")

        if H.reset() >= 300 or not H.wait_for(
            lambda: not firing_alerts(ctx.urls["grafana"]), 150, 3,
        ):
            raise RuntimeError("the first fault did not clear")
        second = start_incident()
        event = H.wait_for(
            lambda: H.last_event(H.connector_events(second["channel_id"]), "investigate_input"),
            120,
        )
        memory_path = proposal["target_path"]
        expected_text = proposal["body"][:4000]
        if not event or not any(
            item["path"] == memory_path and item["text"] == expected_text
            for item in event["data"].get("memories", [])
        ):
            raise RuntimeError("second investigation input did not contain the approved memory text")
        print("OK the second investigation received the approved memory text without a restart")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    finally:
        H.reset()


if __name__ == "__main__":
    sys.exit(main())
