"""In-memory fake store with the same repository interface as PostgresStore (for unit tests)."""

import threading

from tools.overrides import InMemoryToolOverrides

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
        self.action_allowlist: dict[tuple[str, str], bool] = {}
        self.action_guardrails: dict[tuple[str, str], bool] = {}
        self.alert_write_enabled: dict[tuple[str, str], bool] = {}
        self.alert_links: dict[tuple[str, str], dict] = {}
        self.alerts: dict[str, dict] = {}
        self.alert_filters: dict[str, dict] = {}
        self.criteria_revisions: list[dict] = []
        self.escalation_decisions: dict[tuple[str, str], dict] = {}
        self.page_decisions: dict[tuple[str, str], dict] = {}
        self.paging_connections: dict[str, dict] = {}
        self.paging_holds: dict[tuple[str, str], dict] = {}
        self.intake_rules: dict[str, dict] = {}
        self.intake_join_tokens: dict[str, dict] = {}
        self.mcp_exposure: dict[str, dict] = {}
        self.tool_overrides = InMemoryToolOverrides(self)
        self.sessions: dict[str, dict] = {}
        self.proposals: dict[str, dict] = {}
        self.events: list[dict] = []
        self.investigation_events: list[dict] = []
        self.ledger_entries: list[dict] = []
        self.evidence: dict[str, dict] = {}
        self.evidence_replay_payloads: dict[str, dict] = {}
        self.investigation_trail: list[dict] = []
        self.tool_calls: dict[tuple[str, str, str], dict] = {}
        self.sandboxes: dict[tuple[str, str], dict] = {}
        self.spend_limits: dict[str, dict] = {}
        self.spend_reviews: dict[tuple[str, str], dict] = {}
        self.usage_events: dict[str, dict] = {}
        self.investigation_units: dict[str, dict] = {}
        self.limits: dict[tuple[str, str, str, str, str], dict] = {}
        self.usage_counters: dict[tuple[str, str, str, str, str, object], dict] = {}
        self.org_settings: dict[str, dict] = {}
        self.investigation_budget_charges: dict[tuple[str, str], list] = {}
        self.investigation_budget_counters: dict[tuple[str, str, str, object], dict] = {}
        self.cap_notifications: dict[tuple[str, str, str, str, str, object, int], dict] = {}
        self.audit_events: dict[str, dict] = {}
        self.action_history: list[dict] = []
        self.audit_imports: dict[tuple[str, str], object] = {}
        self.channel_settings: dict[tuple[str, str], dict] = {}
        self.workers: dict[tuple[str, str, str], dict] = {}
        self.incident_state: dict[tuple[str, str], dict] = {}
        self.schedules: dict[str, dict] = {}
        self.schedule_fires: dict[str, dict] = {}
        self.slack_connections: dict[tuple[str, str], dict] = {}
        self.legacy_state_imports: dict[tuple[str, str], dict] = {}
        self.hypotheses: dict[str, dict] = {}
        self.hypothesis_evidence: dict[tuple[str, str, str], dict] = {}
        self.hypothesis_status_history: list[dict] = []
        self.hypothesis_test_runs: dict[str, dict] = {}
        self.report_revisions: list[dict] = []
        self.investigation_followups: list[dict] = []
        self.feedback: dict[str, dict] = {}
        self.feedback_events: list[dict] = []
        self.investigation_lineage: dict[tuple[str, str, str], dict] = {}
        self.milestones: dict[tuple[str, str, str], dict] = {}
        self.issues: dict[str, dict] = {}
        self.issue_links: dict[tuple[str, str], dict] = {}
        self.issue_proposals: dict[str, dict] = {}
        self.step_runs: dict[str, dict] = {}
        self.action_dispatches: dict[str, dict] = {}
        self.investigation_leases: dict[str, dict] = {}
        self.tasks: dict[str, dict] = {}
        self.judge_guards: dict[str, dict] = {}
        self.knowledge_documents: dict[tuple[str, str], dict] = {}
        self.knowledge_versions: list[dict] = []
        self.knowledge_proposals: dict[str, dict] = {}
        self.instructions: dict[tuple[str, str, str | None], str] = {}
        self.knowledge_alert_links: dict[tuple[str, str, str], dict] = {}
        self.skills: dict[tuple[str, str], dict] = {}
        self.skill_files: dict[tuple[str, str], dict] = {}
        self.tool_policies: dict[tuple[str, str, str, str | None], dict] = {}
        self.worker_policies: dict[tuple[str, str], dict] = {}
        self.setup_checklist: dict[str, dict] = {}
        self.user_oauth_tokens: dict[tuple[str, str, str], dict] = {}
        self._event_seq = 0
        self._ledger_seq = 0
        self._hypothesis_history_seq = 0

    def next_event_seq(self) -> int:
        self._event_seq += 1
        return self._event_seq

    def next_ledger_id(self) -> int:
        self._ledger_seq += 1
        return self._ledger_seq

    def next_hypothesis_history_id(self) -> int:
        self._hypothesis_history_seq += 1
        return self._hypothesis_history_seq


class MemoryStore:
    """In-memory client matching PostgresStore's interface for repository functions."""

    is_memory = True

    def __init__(self, db: MemoryDatabase | None = None, *, crypto=None):
        self.db = db if db is not None else MemoryDatabase()
        self.crypto = crypto
