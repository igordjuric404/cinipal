"""Event log backed by the Postgres events table (or in-memory store in unit tests)."""

from .store import DEFAULT_ORG_ID, MemoryStore
from .store import events as store_events


class EventLog:
    def __init__(self, path: str = "/data/events.jsonl", store=None, org_id: str = DEFAULT_ORG_ID):
        # Kept as an attribute for callers (e.g. runbook.py) that derive data paths from it.
        self.path = path
        self.store = store if store is not None else MemoryStore()
        self.org_id = org_id

    def add(
        self,
        incident_id: str,
        type_: str,
        data: dict | None = None,
        *,
        investigation_id: str | None = None,
    ) -> dict:
        row = store_events.append_event(
            self.store,
            self.org_id,
            incident_id=incident_id,
            type_=type_,
            data=data,
            investigation_id=investigation_id,
        )
        ev = {
            "ts": row["ts"],
            "incident_id": row["incident_id"],
            "type": row["type"],
            "data": row["data"],
        }
        print(f"event {incident_id} {type_}", flush=True)
        return ev

    def get(self, incident_id: str | None = None) -> list[dict]:
        rows = store_events.list_events(
            self.store,
            self.org_id,
            incident_id=incident_id,
        )
        return [
            {
                "ts": r["ts"],
                "incident_id": r["incident_id"],
                "type": r["type"],
                "data": r["data"],
            }
            for r in rows
        ]
