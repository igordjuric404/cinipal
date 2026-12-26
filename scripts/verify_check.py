"""Start one demo fault and require a reproduced metric before the finding is posted.

With the isolated test Slack stack up in real agent mode:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/verify_check.py
"""

import sys

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402


def main() -> int:
    before = {row["channel_id"] for row in H.standin_incidents() if row.get("channel_id")}
    H.start_fault("stale-price-import", {}).raise_for_status()
    try:
        channel = H.wait_for(lambda: next((
            row["channel_id"] for row in H.standin_incidents()
            if row.get("channel_id") and row["channel_id"] not in before
            and row.get("channel_name", "").endswith("-staleprices")
        ), None), 150)
        if not channel:
            print("FAIL: no StalePrices incident")
            return 1

        def posted_events():
            rows = H.connector_events(channel)
            if any(row["type"] == "root_cause_posted" for row in rows):
                return rows
            return None

        events = H.wait_for(posted_events, 540)
        for event in events or []:
            if event["type"] == "root_cause_posted":
                break
            if event["type"] == "findings_verified":
                data = event["data"]
                if data["verified"] and data["metric_reproduced"]:
                    print(f"PASS: {channel} reproduced a metric point before posting the finding")
                    return 0
        print(f"FAIL: {channel} did not verify a metric point before posting")
        return 1
    finally:
        H.reset()


if __name__ == "__main__":
    sys.exit(main())
