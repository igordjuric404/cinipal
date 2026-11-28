"""Event log: one JSON object per line in a file, plus an index in memory."""

import json
import os
import threading
from collections import defaultdict
from datetime import datetime, timezone


class EventLog:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()
        self.by_incident: dict[str, list] = defaultdict(list)
        self.all: list = []
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path):
            with open(path) as f:
                for line in f:
                    try:
                        self._index(json.loads(line))
                    except json.JSONDecodeError:
                        pass

    def _index(self, ev: dict) -> None:
        self.all.append(ev)
        self.by_incident[ev.get("incident_id", "")].append(ev)

    def add(self, incident_id: str, type_: str, data: dict | None = None) -> dict:
        ev = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "incident_id": incident_id,
            "type": type_,
            "data": data or {},
        }
        with self.lock:
            with open(self.path, "a") as f:
                f.write(json.dumps(ev) + "\n")
            self._index(ev)
        print(f"event {incident_id} {type_}", flush=True)
        return ev

    def get(self, incident_id: str | None = None) -> list:
        with self.lock:
            return list(self.by_incident.get(incident_id, [])) if incident_id else list(self.all)
