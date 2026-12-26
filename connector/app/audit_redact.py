"""Redaction and per-activity storage allow-list applied before any audit row is written (M06-02).

Layers (all applied fail-closed before persistence):
1. Telemetry guard (REQ-DEP-138): `usage` category accepts only integer, enum and ID fields;
   any free-text string or disallowed value is rejected with TelemetryValidationError.
2. Per-activity_type field allow-list (REQ-GOV-097): fields not on the allow-list are dropped.
   Tool `params`, tool response bodies and free-text `reason` are never on any allow-list.
3. Sensitive header replacement (REQ-GOV-099): sensitive header values become literal `REDACTED`.
4. Secret stripping (REQ-GOV-098, REQ-DEP-066): reuses `messages.redact` plus Bearer/Basic and
   long hex secret patterns -> `[redacted]`.
5. PII redaction (D25): Microsoft Presidio (`presidio-analyzer` / `presidio-anonymizer`) with
   custom recognizers, configured via `audit.redaction.patterns` (`email`, `card`, `ssn`, `phone`,
   all on by default) -> `[pii]`.
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from pathlib import Path
from typing import Any

import spacy
import tldextract
import yaml
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.nlp_engine import SpacyNlpEngine
from presidio_analyzer.predefined_recognizers import (
    CreditCardRecognizer,
    EmailRecognizer,
    UsSsnRecognizer,
)
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

from . import messages as M

REDACTED_HEADER = "REDACTED"
REDACTED_SECRET = "[redacted]"
REDACTED_PII = "[pii]"

SENSITIVE_HEADER_EXACT = frozenset({
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "proxy-authorization",
})
SENSITIVE_HEADER_SUBSTRINGS = ("token", "secret", "password")

HEADER_FIELD_NAMES = frozenset({"headers", "request_headers", "response_headers"})

# Additional secret forms beyond messages.redact: Bearer/Basic auth values, key=value secret
# forms in URLs/logs, and long hex secrets (32+ hex).
_AUTH_SCHEME_RE = re.compile(r"\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}\b", re.IGNORECASE)
_CINIPAL_KEY_RE = re.compile(r"\bnk_(?:personal|mcp|admin|service_account)_[A-Za-z0-9_-]{20,}\b")
_TURN_TOKEN_RE = re.compile(r"\bct1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_KV_SECRET_RE = re.compile(
    r"""(?i)(\b[A-Za-z0-9_.-]*(?:api_?key|token|secret|password|passwd|pwd)\s*=\s*)(?:"[^"]*"|'[^']*'|[^\s&;,"']+)"""
)
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_LONG_HEX_RE = re.compile(r"(?<![A-Fa-f0-9])[A-Fa-f0-9]{32,}(?![A-Fa-f0-9])")

# PII pattern names configurable under `audit.redaction.patterns` (all on by default per M06-02:63).
PATTERN_TO_ENTITY: dict[str, str] = {
    "email": "EMAIL_ADDRESS",
    "card": "CREDIT_CARD",
    "ssn": "US_SSN",
    "phone": "PHONE_NUMBER",
}
DEFAULT_PII_PATTERNS: dict[str, bool] = {name: True for name in PATTERN_TO_ENTITY}

# Sub-field allow-list for `seen_before` on `root_cause_posted`.
SEEN_BEFORE_ALLOWLIST = frozenset({"runbook_id", "source", "count", "exists"})
PERMISSION_CHANGE_ALLOWLIST = frozenset({"field", "from", "to"})

# Strict per-activity_type payload allow-list (REQ-GOV-097).
# Tool `params`, tool response bodies (`result`, `response_body`, ...) and free-text `reason`
# are intentionally excluded from every list.
ACTIVITY_ALLOWLIST: dict[str, frozenset[str]] = {
    # Action events
    "action_proposed": frozenset({"type", "message_ts", "allowed", "action", "target", "param_names", "policy_reason"}),
    "action_requested": frozenset({"type", "message_ts", "allowed", "action", "target", "param_names", "policy_reason"}),
    "action_approved": frozenset({"type", "click_source", "policy_reason", "approver", "proposing_agent"}),
    "action_rejected": frozenset({"type", "policy_reason"}),
    "action_dismissed": frozenset({"type"}),
    "action_expired": frozenset({"type"}),
    "action_started": frozenset({"type", "identity"}),
    "action_result": frozenset({
        "type", "action", "target", "http_status", "param_names", "policy_reason", "identity", "outcome",
        "response_hash", "approver", "proposing_agent", "workflow_outcome",
    }),
    "action_executed": frozenset({
        "type", "action", "target", "http_status", "param_names", "policy_reason", "identity", "outcome",
        "response_hash", "approver", "proposing_agent",
    }),
    "action_failed": frozenset({
        "type", "action", "target", "http_status", "param_names", "error_kind", "policy_reason", "identity", "outcome",
        "response_hash", "approver", "proposing_agent",
    }),
    "action_unknown": frozenset({
        "type", "action", "target", "http_status", "param_names", "error_kind", "policy_reason", "identity", "outcome",
        "response_hash", "approver", "proposing_agent",
    }),
    "action_click_after_end": frozenset({"type", "approve", "click_source"}),
    "action_click_refused": frozenset({"type", "approve", "source", "click_source"}),
    "action_proposed_after_end": frozenset({"type"}),
    "actions_ended": frozenset({"type", "reset", "pending_proposals"}),
    # Retention runs (M04-09): counts only
    "retention_run": frozenset({
        "type", "events", "ledger_entries", "evidence", "step_runs", "hypothesis_test_runs",
        "investigation_events", "volumes", "alerts_redacted", "alert_payloads_expired", "cleanup_retries",
    }),
    "audit_purged": frozenset({"type", "count", "retention_days", "cutoff"}),
    "integration.created": frozenset({"type", "integration_id", "name", "plugin", "created_by"}),
    "integration.updated": frozenset({"type", "integration_id", "name", "plugin", "created_by"}),
    "integration.deleted": frozenset({"type", "integration_id", "name", "plugin", "created_by"}),
    # Tool permission policy changes (M12-01, REQ-ADM-018)
    "tool_permissions_updated": frozenset({"type", "changes", "tool", "integration_key", "scope", "from", "to"}),
    "write_setting_changed": frozenset({"setting", "enabled"}),
    "alert_filter_created": frozenset({"filter_id", "level", "pending_level"}),
    "alert_filter_updated": frozenset({"filter_id", "level", "pending_level", "previous_level", "previous_pending_level"}),
    "alert_filter_deleted": frozenset({"filter_id", "level", "pending_level"}),
    "alert_filter_applied": frozenset({"filter_id", "level", "previous_level", "previous_pending_level"}),
    "permission_checked": frozenset({"type", "stage", "decision", "permission", "tool", "source"}),
    "write_refused": frozenset({"type", "reason", "stage", "identity"}),
    "approval_refused": frozenset({
        "type", "approve", "source", "click_source", "stage", "reason", "outcome",
        "actor", "actor_id", "user_id", "slack_user_id", "approval_denied_reason",
        "required_permissions",
    }),
    # Investigation events
    "investigate_input": frozenset({"type", "filter_id", "filter_level", "deep_path"}),
    "agent_started": frozenset({
        "type", "session_id", "container", "auth", "api_key_source",
        "origin", "trigger_class", "trigger_source", "owner_user_id", "started_by", "turn_id",
        "requester",
    }),
    "agent_resumed": frozenset({"type", "session_id", "container", "turn"}),
    "agent_retried": frozenset({"type", "turn", "container", "retry", "delay_s"}),
    "agent_finished": frozenset({"type", "session_id", "ok", "turn_id"}),
    "investigation_started": frozenset({
        "type", "ts", "thread_ts", "source", "trigger_class", "trigger_source", "origin",
    }),
    "investigation_failed": frozenset({"type", "ts", "thread_ts"}),
    "investigation_finished": frozenset({"type", "thread_ts"}),
    "alert_correction": frozenset({"type", "thread_ts"}),
    "alert_verdict": frozenset({"type", "verdict", "thread_ts"}),
    "spend_review_requested": frozenset({"type"}),
    "root_cause_posted": frozenset({
        "type", "message_ts", "seen_before", "fix_action", "evidence_refs",
        "trail_id", "evidence_ids", "turn_id",
    }),
    "issue_linked": frozenset({"type", "issue_id", "match_reason", "linked_by"}),
    "issue_proposed": frozenset({"type", "issue_proposal_id", "component", "message_ts"}),
    "issue_created": frozenset({"type", "issue_id", "issue_proposal_id", "linked_by"}),
    "issue_proposal_linked": frozenset({"type", "issue_id", "issue_proposal_id", "linked_by"}),
    "issue_rejected": frozenset({"type", "issue_proposal_id"}),
    "issue_unlinked": frozenset({"type", "issue_id"}),
    "issue_click_refused": frozenset({"type"}),
    "issue_failed": frozenset({"type", "step"}),
    "recovery_posted": frozenset({"type", "message_ts"}),
    "investigation_refused": frozenset({"type", "ts", "trigger_class", "trigger_source", "origin"}),
    "escalation_triggered": frozenset({"type", "trigger_class", "trigger_source"}),
    "limit_check_unavailable": frozenset({"type", "trigger_class", "trigger_source"}),
    "stop_requested": frozenset({"type", "actor_id", "end_reason", "session_id"}),
    "ended": frozenset({"type", "actor_id", "end_reason", "session_id", "killed_containers"}),
    "investigation_stopped": frozenset({
        "type", "investigation_id", "actor_id", "cancelled_queued", "cancelled_children", "revision_id",
    }),
    # Chat events
    "question_received": frozenset({
        "type", "ts", "thread_ts", "source", "trigger_class", "trigger_source", "origin",
    }),
    "question_answered": frozenset({"type", "ts", "reply_ts", "session_id"}),
    "question_failed": frozenset({"type", "ts", "reply_ts"}),
    "question_outside_incident": frozenset({"type", "ts", "source"}),
    "question_refused": frozenset({"type", "ts", "source"}),
    # Knowledge / runbook events
    "skill_invoked": frozenset({"type", "skill_name", "investigation_id", "alert_name", "turn", "at"}),
    "runbook_turn_queued": frozenset({"type", "runbook_id", "runbook_exists", "cited"}),
    "runbook_drafted": frozenset({
        "type", "draft_id", "runbook_id", "kind", "message_ts",
        "cited_runbook_id", "chars", "cut", "session_id",
    }),
    "runbook_edit_opened": frozenset({"type", "draft_id", "source", "ok"}),
    "runbook_saved": frozenset({"type", "draft_id", "runbook_id", "kind", "source", "edited"}),
    "runbook_discarded": frozenset({"type", "draft_id", "source"}),
    "runbook_click_ignored": frozenset({"type", "what", "draft_id", "source"}),
    "runbook_stale": frozenset({"type", "draft_id", "runbook_id"}),
    "runbook_failed": frozenset({"type"}),
    "runbook_save_failed": frozenset({"type", "draft_id"}),
    # Judge events
    "judge_pressed": frozenset({"type", "ts", "message_ts", "click_source", "source"}),
    "judge_started": frozenset({"type", "ts", "message_ts", "source"}),
    "judge_start_failed": frozenset({"type", "ts"}),
    "judge_start_posted": frozenset({"type", "ts", "message_ts"}),
    "judge_start_retired": frozenset({"type", "ts", "message_ts"}),
    "judge_pin_failed": frozenset({"type", "ts"}),
    "judge_linked": frozenset({"type", "ts", "message_ts"}),
    "judge_ended": frozenset({"type", "ts", "reset"}),
    "judge_reset_failed": frozenset({"type", "ts"}),
    "judge_aborted": frozenset({"type", "ts"}),
    "judge_state_corrupt": frozenset({"type", "ts"}),
    # System events
    "preflight_posted": frozenset({"type", "message_ts"}),
    "preflight_clicked": frozenset({"type"}),
    "channel_seen": frozenset({"type"}),
    "bot_joined": frozenset({"type"}),
    "error": frozenset({"type"}),
    # Identity, role, and API events (M06-06)
    "auth.login": frozenset({"type", "auth_method", "session_id", "outcome"}),
    "auth.logout": frozenset({"type", "auth_method", "session_id", "outcome"}),
    "auth.failed": frozenset({"type", "auth_method", "error_code", "http_status", "outcome"}),
    "role.changed": frozenset({"type", "target_user_id", "old_role", "new_role", "outcome"}),
    "api.request": frozenset({
        "type", "method", "path_template", "path", "http_status", "status_code",
        "principal_id", "principal_type", "auth_method",
        "headers", "request_headers", "response_headers", "duration_ms", "outcome",
    }),
    # API and outbound integration events (REQ-GOV-099 / M06-05 / M06-06)
    "api_request": frozenset({
        "type", "method", "url", "path", "http_status", "status_code",
        "headers", "request_headers", "response_headers", "duration_ms", "outcome",
    }),
    "api_activity": frozenset({
        "type", "method", "url", "path", "http_status", "status_code",
        "headers", "request_headers", "response_headers", "duration_ms", "outcome",
    }),
    "outbound_call": frozenset({
        "type", "method", "url", "path", "http_status", "status_code",
        "body_bytes", "body_hash", "headers", "request_headers", "response_headers",
        "duration_ms", "outcome",
    }),
    "integration_call": frozenset({
        "type", "audit", "method", "url", "request_body_bytes", "request_body_sha256",
        "status", "outcome", "error", "duration_ms",
    }),
    # Gateway HTTP audit events (M17-08, REQ-INT-017)
    "http_request": frozenset({
        "audit", "method", "url", "body", "status", "integration_key", "outcome", "ts",
    }),
    # Usage / telemetry events (REQ-DEP-138)
    "usage_recorded": frozenset({
        "type", "billable_action", "status", "trigger_class", "trigger_source", "origin",
        "cost_basis", "input_tokens", "output_tokens", "turns", "count", "duration_ms",
        "investigation_id", "run_id", "session_id", "incident_id", "org_id", "user_id", "team_id",
    }),
    # Access control denials (M15-02)
    "follow_up_denied": frozenset({"type", "action", "surface", "session_id"}),
    "access_denied": frozenset({"type", "action", "required_role"}),
    "scratchpad_updated": frozenset({"type", "turn", "worker_id", "mitigation_status", "citation_count"}),
    "scratchpad_invalid": frozenset({"type", "turn", "retry_marked", "reason_count"}),
    "schedule_created": frozenset({"type", "user_id", "schedule_id", "kind"}),
    "schedule_updated": frozenset({"type", "user_id", "schedule_id", "status"}),
    "schedule_deleted": frozenset({"type", "user_id", "schedule_id"}),
    "schedule_fired": frozenset({"type", "schedule_id", "idempotency_key", "fired_for"}),
    # Post-incident self-assessment and repeat-work detection (M13-05)
    "self_assessment": frozenset({"type", "root_cause_right", "confidence", "session_id"}),
    "repeat_detected": frozenset({"type", "alert_rule", "runbook_path", "permalink"}),
}

DEFAULT_ALLOWLIST = frozenset({"type", "message_ts", "ts", "http_status", "ok"})

# Usage telemetry enum & ID validation (REQ-DEP-138).
USAGE_ENUM_VALUES: dict[str, frozenset[str]] = {
    "billable_action": frozenset({"investigation", "chat", "ask", "verify", "runbook", "scheduled"}),
    "status": frozenset({"running", "completed", "failed", "refused", "skipped", "cancelled"}),
    "trigger_class": frozenset({"auto", "human"}),
    "trigger_source": frozenset({"alert", "judge", "slack_mention", "slack_dm", "web", "api_user", "schedule"}),
    "origin": frozenset({"slack", "web", "api", "teams", "schedule"}),
    "cost_basis": frozenset({"subscription", "api", "estimated", "none"}),
}
_USAGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")

# Fields that carry opaque timestamps or identifiers where PII phone/SSN scanners should not run
# (secret stripping still runs on every string).
_TIMESTAMP_OR_ID_KEYS = frozenset({
    "message_ts", "reply_ts", "ts", "thread_ts", "session_id", "draft_id",
    "runbook_id", "cited_runbook_id", "body_hash", "target_user_id", "principal_id", "approver", "filter_id",
    "turn_id", "trail_id",
})


class AuditRedactionError(ValueError):
    """Raised when audit payload redaction fails (fail-closed)."""


class TelemetryValidationError(AuditRedactionError):
    """Raised when a `usage` telemetry record contains a disallowed or free-text value."""


class _BlankSpacyNlpEngine(SpacyNlpEngine):
    """Offline spaCy NLP engine using a blank English pipeline (no external model download)."""

    def load(self) -> None:
        self.nlp = {"en": spacy.blank("en")}


class _OfflineEmailRecognizer(EmailRecognizer):
    """Presidio EmailRecognizer configured to use tldextract's bundled snapshot without network."""

    def __init__(self) -> None:
        super().__init__()
        self._tld_extract = tldextract.TLDExtract(suffix_list_urls=())

    def validate_result(self, pattern_text: str) -> bool:
        result = self._tld_extract(pattern_text)
        return bool(result.domain and result.suffix)


_ENGINE_LOCK = threading.Lock()
_ANALYZER: AnalyzerEngine | None = None
_ANONYMIZER: AnonymizerEngine | None = None


def _get_presidio_engines() -> tuple[AnalyzerEngine, AnonymizerEngine]:
    """Lazily initialize and cache the offline Presidio analyzer and anonymizer."""
    global _ANALYZER, _ANONYMIZER
    if _ANALYZER is not None and _ANONYMIZER is not None:
        return _ANALYZER, _ANONYMIZER
    with _ENGINE_LOCK:
        if _ANALYZER is not None and _ANONYMIZER is not None:
            return _ANALYZER, _ANONYMIZER
        nlp_engine = _BlankSpacyNlpEngine(models=[{"lang_code": "en", "model_name": "en"}])
        registry = RecognizerRegistry(supported_languages=["en"])
        registry.add_recognizer(_OfflineEmailRecognizer())
        # Catch emails inside URL query parameters (e.g. ?contact=user@example.com&...) where
        # RFC 5322's `=` local-part character would otherwise merge the parameter name.
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity="EMAIL_ADDRESS",
                name="CinipalEmailRecognizer",
                patterns=[
                    Pattern(
                        name="email_standard",
                        regex=r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])",
                        score=0.85,
                    ),
                ],
            )
        )
        registry.add_recognizer(CreditCardRecognizer())
        registry.add_recognizer(UsSsnRecognizer())
        # Custom Presidio recognizer for bare US SSNs without requiring surrounding context words.
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity="US_SSN",
                name="CinipalUsSsnRecognizer",
                patterns=[
                    Pattern(
                        name="us_ssn_dashed",
                        regex=r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b",
                        score=0.85,
                    ),
                ],
            )
        )
        # Custom Presidio recognizer for formatted phone numbers and E.164 numbers,
        # avoiding false positives on Slack timestamps (e.g. 1700000000.000100).
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity="PHONE_NUMBER",
                name="CinipalPhoneRecognizer",
                patterns=[
                    Pattern(
                        name="phone_formatted",
                        regex=r"(?<!\d)(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)[-.\s]?|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)",
                        score=0.8,
                    ),
                    Pattern(
                        name="phone_e164",
                        regex=r"(?<!\w)\+[1-9]\d{7,14}(?!\d)",
                        score=0.8,
                    ),
                ],
            )
        )
        _ANALYZER = AnalyzerEngine(
            nlp_engine=nlp_engine,
            registry=registry,
            supported_languages=["en"],
        )
        _ANONYMIZER = AnonymizerEngine()
        return _ANALYZER, _ANONYMIZER


def is_sensitive_header(name: str) -> bool:
    """Case-insensitive check for headers whose values must be replaced with literal `REDACTED`."""
    low = str(name).strip().lower()
    if low in SENSITIVE_HEADER_EXACT:
        return True
    return any(sub in low for sub in SENSITIVE_HEADER_SUBSTRINGS)


def _normalize_patterns(raw: Any) -> dict[str, bool]:
    if raw is None:
        return dict(DEFAULT_PII_PATTERNS)
    if isinstance(raw, dict):
        result = dict(DEFAULT_PII_PATTERNS)
        for key, val in raw.items():
            name = str(key).strip().lower()
            if name not in PATTERN_TO_ENTITY:
                raise AuditRedactionError(f"unknown audit.redaction.patterns entry: {key!r}")
            result[name] = bool(val)
        return result
    if isinstance(raw, (list, tuple, set, frozenset)):
        names = {str(x).strip().lower() for x in raw}
        unknown = names - set(PATTERN_TO_ENTITY)
        if unknown:
            raise AuditRedactionError(f"unknown audit.redaction.patterns entries: {sorted(unknown)}")
        return {name: (name in names) for name in PATTERN_TO_ENTITY}
    raise AuditRedactionError(f"invalid audit.redaction.patterns config: {type(raw).__name__}")


def load_redaction_patterns(config_path: str | Path | None = None, *, required: bool = False) -> dict[str, bool]:
    """Load `audit.redaction.patterns` from YAML/JSON config file; defaults to all PII patterns on."""
    raw_path = config_path or os.environ.get("CINIPAL_AUDIT_CONFIG") or os.environ.get("CINIPAL_CONFIG_FILE")
    if not raw_path:
        if required and not DEFAULT_PII_PATTERNS:
            raise AuditRedactionError("built-in redaction rules unavailable")
        return dict(DEFAULT_PII_PATTERNS)
    path = Path(raw_path)
    if not path.is_file():
        if required:
            raise AuditRedactionError("redaction config unavailable")
        return dict(DEFAULT_PII_PATTERNS)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        doc = json.loads(text) if text.strip() else {}
    else:
        doc = yaml.safe_load(text) or {}
    if not isinstance(doc, dict):
        raise AuditRedactionError("audit config root must be a mapping")
    audit_cfg = doc.get("audit") or {}
    redaction_cfg = audit_cfg.get("redaction") if isinstance(audit_cfg, dict) else {}
    patterns_raw = redaction_cfg.get("patterns") if isinstance(redaction_cfg, dict) else None
    if required and patterns_raw is None:
        raise AuditRedactionError("redaction rules unavailable")
    return _normalize_patterns(patterns_raw)


def redact_secrets(text: str) -> str:
    """Strip tokens and env secret forms (via messages.redact), auth schemes, key=value secrets, and long hex."""
    cleaned = M.redact(text)
    cleaned = _AUTH_SCHEME_RE.sub(REDACTED_SECRET, cleaned)
    cleaned = _CINIPAL_KEY_RE.sub(REDACTED_SECRET, cleaned)
    cleaned = _TURN_TOKEN_RE.sub(REDACTED_SECRET, cleaned)
    cleaned = _KV_SECRET_RE.sub(rf"\1{REDACTED_SECRET}", cleaned)
    cleaned = _LONG_HEX_RE.sub(REDACTED_SECRET, cleaned)
    return cleaned


def redact_pii(text: str, patterns: dict[str, bool] | None = None) -> str:
    """Run Microsoft Presidio on `text` for enabled PII patterns, replacing matches with `[pii]`."""
    if not text:
        return text
    active = _normalize_patterns(patterns) if patterns is not None else load_redaction_patterns()
    entities = [entity for name, entity in PATTERN_TO_ENTITY.items() if active.get(name)]
    if not entities:
        return text
    analyzer, anonymizer = _get_presidio_engines()
    results = analyzer.analyze(text=text, language="en", entities=entities)
    if not results:
        return text
    out = anonymizer.anonymize(
        text=text,
        analyzer_results=results,
        operators={"DEFAULT": OperatorConfig("replace", {"new_value": REDACTED_PII})},
    )
    return out.text


def redact_text(
    text: str,
    *,
    patterns: dict[str, bool] | None = None,
    skip_pii: bool = False,
) -> str:
    """Strip NULs, secrets, and (unless skipped for opaque IDs/timestamps) PII from a string."""
    cleaned = str(text).replace("\x00", "")
    cleaned = redact_secrets(cleaned)
    if not skip_pii:
        cleaned = redact_pii(cleaned, patterns=patterns)
    return cleaned


def redact_headers(headers: dict[str, Any], *, patterns: dict[str, bool] | None = None) -> dict[str, Any]:
    """Replace sensitive header values with literal `REDACTED` and redact other header values."""
    out: dict[str, Any] = {}
    for k, v in headers.items():
        name = str(k).replace("\x00", "")
        if is_sensitive_header(name):
            if isinstance(v, list):
                out[name] = [REDACTED_HEADER for _ in v]
            else:
                out[name] = REDACTED_HEADER
        elif isinstance(v, str):
            out[name] = redact_text(v, patterns=patterns)
        elif isinstance(v, list):
            out[name] = [
                redact_text(item, patterns=patterns) if isinstance(item, str) else item
                for item in v
                if isinstance(item, (str, int, float, bool))
            ]
        elif isinstance(v, (int, float, bool)):
            out[name] = v
    return out


def redact_tool_args(value: Any, *, scrub=lambda text: text, patterns=None) -> Any:
    if patterns is None:
        patterns = load_redaction_patterns(required=True)
    if isinstance(value, dict):
        return {
            redact_text(scrub(key), patterns=patterns): (
                REDACTED_SECRET if is_sensitive_header(key) or key.lower() in {"api_key", "apikey", "pwd", "passwd"}
                else redact_tool_args(item, scrub=scrub, patterns=patterns)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_tool_args(item, scrub=scrub, patterns=patterns) for item in value]
    if isinstance(value, str):
        return redact_text(scrub(value), patterns=patterns)
    return value


def _is_valid_usage_string(key: str, value: str) -> bool:
    if not value or any(c.isspace() for c in value):
        return False
    if key in USAGE_ENUM_VALUES:
        return value in USAGE_ENUM_VALUES[key]
    # Reject anything that looks like a secret or email.
    if "@" in value or redact_secrets(value) != value:
        return False
    # Accept UUIDs directly.
    try:
        uuid.UUID(value)
        return True
    except ValueError:
        pass
    return bool(_USAGE_ID_RE.fullmatch(value))


def _validate_usage_payload(payload: dict[str, Any]) -> None:
    """Enforce REQ-DEP-138: usage telemetry accepts only integer, enum, and ID fields."""
    for key, value in payload.items():
        if value is None:
            continue
        if isinstance(value, bool):
            raise TelemetryValidationError(
                f"usage telemetry field {key!r} must be an integer, enum, or ID (got bool)"
            )
        if isinstance(value, int):
            continue
        if isinstance(value, str):
            if not _is_valid_usage_string(str(key), value):
                raise TelemetryValidationError(
                    f"usage telemetry field {key!r} contains disallowed free-text or non-ID value"
                )
            continue
        raise TelemetryValidationError(
            f"usage telemetry field {key!r} must be an integer, enum, or ID (got {type(value).__name__})"
        )


def _redact_requester(value: Any, *, patterns: dict[str, bool]) -> dict[str, Any] | None:
    """Keep the M03-12 requester identity, dropping anything outside its small schema."""
    if not isinstance(value, dict):
        return None
    out: dict[str, Any] = {}
    for key in ("person_id", "api_key_owner_id", "source", "acting_as", "slack_user_id"):
        item = value.get(key)
        if item is None and key in ("person_id", "api_key_owner_id") and key in value:
            out[key] = None
        elif isinstance(item, str) and item:
            out[key] = redact_text(item, patterns=patterns, skip_pii=True)
    if isinstance(value.get("identity_confirmed"), bool):
        out["identity_confirmed"] = value["identity_confirmed"]
    return out or None


def _redact_seen_before(value: Any, *, patterns: dict[str, bool]) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    out: dict[str, Any] = {}
    for k, v in value.items():
        if k not in SEEN_BEFORE_ALLOWLIST:
            continue
        if isinstance(v, str):
            out[k] = redact_text(v, patterns=patterns, skip_pii=(k in _TIMESTAMP_OR_ID_KEYS))
        elif isinstance(v, (int, bool)):
            out[k] = v
    return out


def _redact_string_list(value: Any, *, patterns: dict[str, bool]) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [
        redact_text(item, patterns=patterns)
        for item in value
        if isinstance(item, str) and item
    ]


def _is_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _redact_permission_changes(value: Any, *, patterns: dict[str, bool]) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    out: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        entry: dict[str, Any] = {}
        for k in ("field", "from", "to"):
            if k not in item:
                continue
            v = item[k]
            if v is None:
                entry[k] = None
            elif isinstance(v, str):
                entry[k] = redact_text(v, patterns=patterns)
            elif isinstance(v, (int, float, bool)):
                entry[k] = v
        if "field" in entry:
            out.append(entry)
    return out


def redact_payload(
    category: str,
    activity_type: str,
    payload: dict[str, Any] | None,
    *,
    patterns: dict[str, bool] | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Filter and redact an audit payload before storage. Fail-closed on any error.

    1. Validates `usage` telemetry records (rejects free-text strings with TelemetryValidationError).
    2. Applies the per-`activity_type` allow-list (unknown fields are dropped).
    3. Replaces sensitive header values with literal `REDACTED`.
    4. Runs secret redaction (`messages.redact` + Bearer/Basic + long hex) and Presidio PII
       redaction (`[pii]`) on every kept string.
    """
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise AuditRedactionError(f"audit payload must be a dict, got {type(payload).__name__}")

    if category == "usage":
        _validate_usage_payload(payload)

    try:
        active_patterns = (
            _normalize_patterns(patterns)
            if patterns is not None
            else load_redaction_patterns(config_path)
        )
        allowed = ACTIVITY_ALLOWLIST.get(activity_type, DEFAULT_ALLOWLIST)
        if category == "usage" and activity_type not in ACTIVITY_ALLOWLIST:
            allowed = ACTIVITY_ALLOWLIST["usage_recorded"]

        cleaned: dict[str, Any] = {}
        for key, value in payload.items():
            if activity_type == "tool_permissions_updated" and key == "from" and value is None:
                cleaned[key] = None
            if key not in allowed or value is None:
                continue
            if key in HEADER_FIELD_NAMES:
                if isinstance(value, dict):
                    cleaned[key] = redact_headers(value, patterns=active_patterns)
                continue
            if key == "seen_before":
                sb = _redact_seen_before(value, patterns=active_patterns)
                if sb is not None:
                    cleaned[key] = sb
                continue
            if key == "requester":
                requester = _redact_requester(value, patterns=active_patterns)
                if requester is not None:
                    cleaned[key] = requester
                continue
            if key == "changes":
                cleaned[key] = _redact_permission_changes(value, patterns=active_patterns)
                continue
            if key in ("evidence_refs", "param_names"):
                cleaned[key] = _redact_string_list(value, patterns=active_patterns)
                continue
            if key == "evidence_ids":
                cleaned[key] = [item for item in value if _is_uuid(item)] if isinstance(value, list) else []
                continue
            if key in ("request_body_sha256", "response_hash"):
                # The long-hex rule would redact a digest. Anything else under this key is dropped.
                if isinstance(value, str) and _SHA256_RE.fullmatch(value):
                    cleaned[key] = value
                continue
            if isinstance(value, str):
                text = redact_text(
                    value,
                    patterns=active_patterns,
                    skip_pii=(key in _TIMESTAMP_OR_ID_KEYS),
                )
                if text or key == "type":
                    cleaned[key] = text or None
            elif isinstance(value, (int, float, bool)):
                cleaned[key] = value
        return cleaned
    except AuditRedactionError:
        raise
    except Exception as exc:
        raise AuditRedactionError(f"audit redaction failed: {exc}") from exc
