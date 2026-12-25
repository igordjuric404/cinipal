"""In-memory fake store with the same repository interface as PostgresStore (for unit tests)."""

import threading

from .db import DEFAULT_ORG_ID, DEFAULT_ORG_NAME, now_utc


class MemoryDatabase:
    """Shared in-memory database state; multiple MemoryStore clients can point to one instance."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.orgs: dict[str, dict] = {
            DEFAULT_ORG_ID: {
                "id": DEFAULT_ORG_ID,
                "org_id": DEFAULT_ORG_ID,
                "name": DEFAULT_ORG_NAME,
                "timezone": "UTC",
                "block_manual_work": False,
                "cap_notify_channel": None,
                "cap_thresholds": [80, 100],
                "created_at": now_utc(),
            }
        }
        self.investigations: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}
        self.proposals: dict[str, dict] = {}
        self.events: list[dict] = []
        self.ledger_entries: list[dict] = []
        self.evidence: dict[str, dict] = {}
        self.sandboxes: dict[tuple[str, str], dict] = {}
        self.usage_events: dict[str, dict] = {}
        self.investigation_units: dict[str, dict] = {}
        self.limits: dict[tuple[str, str, str, str, str], dict] = {}
        self.usage_counters: dict[tuple[str, str, str, str, str, object], dict] = {}
        self.cap_notifications: dict[tuple[str, str, str, str, str, object, int], dict] = {}
        self.audit_events: dict[str, dict] = {}
        self.audit_imports: dict[tuple[str, str], object] = {}
        self.knowledge_documents: dict[tuple[str, str], dict] = {}
        self.knowledge_versions: list[dict] = []
        self.knowledge_alert_links: dict[tuple[str, str], dict] = {}
        self.org_settings: dict[str, dict] = {}
        self.budget_counters: dict[tuple[str, str, str, object], int] = {}
        self.issues: dict[str, dict] = {}
        self.issue_links: dict[tuple[str, str], dict] = {}
        self.feedback: dict[str, dict] = {}
        self._event_seq = 0
        self._ledger_seq = 0

    def next_event_seq(self) -> int:
        self._event_seq += 1
        return self._event_seq

    def next_ledger_id(self) -> int:
        self._ledger_seq += 1
        return self._ledger_seq


class MemoryStore:
    """In-memory client matching PostgresStore's interface for repository functions."""

    is_memory = True

    def __init__(self, db: MemoryDatabase | None = None, cipher=None):
        self.db = db if db is not None else MemoryDatabase()
        self.cipher = cipher

    def encryption_cipher(self):
        return self.cipher
