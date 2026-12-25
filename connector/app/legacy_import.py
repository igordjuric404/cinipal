"""M01-06: Redacted legacy state import and cut-over rules (D21).

Moves legacy connector files (`events.jsonl`, and via the same cut-over rules M01-04's
`runbook-drafts.json` and `judge-state.json`) into Postgres without persisting unredacted
history:
1. Redact and apply the M06 storage allow-list BEFORE the first database write (fail-closed).
2. Deduplicate `events.jsonl` on `(ts, incident_id, type)` and map rows to investigation IDs.
3. Verify persisted counts before removing the raw file from the app's data directory.
4. Only mark cut-over complete after both verification and raw-file removal succeed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import audit, audit_redact
from .store import legacy_import as store_legacy
from .store.legacy_import import LegacyImportVerificationError

EVENTS_SOURCE = "events.jsonl"
DRAFTS_SOURCE = "runbook-drafts.json"
JUDGE_STATE_SOURCE = "judge-state.json"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

# Storage allow-lists for M01-04 legacy state cut-over (runbook-drafts.json, judge-state.json).
DRAFT_ALLOWLIST = frozenset({
    "id", "channel", "channel_name", "message_ts", "state", "runbook_id", "kind",
    "base_sha", "what_changed", "text", "cut", "created_at", "session_id", "incident",
})
DRAFT_INCIDENT_ALLOWLIST = frozenset({
    "summary", "component", "trigger", "fix_action", "fix_target",
    "fix_approved_by", "fix_approved_name", "recovery",
})
_DRAFT_ID_KEYS = frozenset({
    "id", "channel", "message_ts", "runbook_id", "base_sha",
    "created_at", "session_id", "fix_approved_by",
})

JUDGE_STATE_ALLOWLIST = frozenset({
    "version", "hub_channel", "start_ts", "running", "last_ended_at",
    "last_incident", "day", "started_today",
})
JUDGE_INCIDENT_ALLOWLIST = frozenset({
    "id", "started_at", "ended_at", "channel", "channel_name",
    "starter", "starter_name", "reply_ts", "reason", "reset",
    "by", "how", "linked_at", "abort",
})
_JUDGE_ID_KEYS = frozenset({
    "hub_channel", "start_ts", "day", "id", "channel", "starter", "reply_ts", "by",
})


@dataclass(frozen=True)
class PreparedImport:
    items: list[dict[str, Any]]
    expected_count: int
    skipped_count: int = 0
    duplicate_count: int = 0


@dataclass(frozen=True)
class CutoverResult:
    source: str
    status: str  # "completed" | "already_completed" | "missing"
    expected_count: int = 0
    imported_count: int = 0
    verified_count: int = 0
    skipped_count: int = 0
    duplicate_count: int = 0
    archived_to: str | None = None


def _parse_utc_timestamp(ts: Any) -> datetime:
    if not isinstance(ts, str) or not ts.strip():
        raise ValueError("timestamp must be a non-empty ISO string")
    parsed = datetime.fromisoformat(ts.strip())
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def legacy_dedupe_key(ts: datetime, incident_id: str, type_: str) -> str:
    """Canonical deduplication key for a legacy event: (ts, incident_id, type)."""
    ts_utc = ts.astimezone(timezone.utc).isoformat()
    return json.dumps([ts_utc, incident_id, type_], separators=(",", ":"))


def legacy_event_uuid(org_id: str, legacy_key: str) -> str:
    return str(uuid.uuid5(uuid.UUID(org_id), f"legacy-event:{legacy_key}"))


def legacy_audit_uuid(org_id: str, legacy_key: str) -> str:
    return str(uuid.uuid5(uuid.UUID(org_id), f"legacy-audit:{legacy_key}"))


def prepare_legacy_events(
    path: str | Path,
    org_id: str,
    *,
    patterns: dict[str, bool] | None = None,
) -> PreparedImport:
    """Read, deduplicate on (ts, incident_id, type), and redact/allowlist events.jsonl.

    Redaction errors (`AuditRedactionError`) propagate fail-closed before any DB write.
    Unreadable/corrupt JSONL lines are counted and skipped.
    """
    items: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    skipped = 0
    duplicates = 0

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if not isinstance(ev, dict):
                    skipped += 1
                    continue
                parsed_ts = _parse_utc_timestamp(ev["ts"])
                raw_type = ev["type"]
                if not isinstance(raw_type, str) or not raw_type.strip():
                    skipped += 1
                    continue
                raw_incident = ev.get("incident_id")
                if raw_incident is not None and not isinstance(raw_incident, str):
                    skipped += 1
                    continue
                raw_data = ev.get("data")
                if raw_data is not None and not isinstance(raw_data, dict):
                    skipped += 1
                    continue
            except (ValueError, KeyError, TypeError, OverflowError):
                skipped += 1
                continue

            incident_id = audit_redact.redact_secrets((raw_incident or "").replace("\x00", ""))
            type_ = audit_redact.redact_secrets(raw_type.replace("\x00", ""))
            lkey = legacy_dedupe_key(parsed_ts, incident_id, type_)
            if lkey in seen_keys:
                duplicates += 1
                continue
            seen_keys.add(lkey)

            category, activity_type, _ = audit.EVENT_MAP.get(
                type_, ("system", type_ or "unknown", "system")
            )
            redacted_data = audit_redact.redact_payload(
                category,
                activity_type,
                raw_data if raw_data is not None else {},
                patterns=patterns,
            )
            audit_event = audit.from_legacy(
                org_id,
                incident_id,
                type_,
                raw_data,
                time=parsed_ts,
                event_id=legacy_audit_uuid(org_id, lkey),
            )
            audit_row = audit_event.to_row()
            if patterns is not None:
                audit_row["payload"] = audit_redact.redact_payload(
                    audit_event.category,
                    audit_event.activity_type,
                    {"type": type_, **(raw_data or {})},
                    patterns=patterns,
                )

            items.append({
                "id": legacy_event_uuid(org_id, lkey),
                "legacy_key": lkey,
                "incident_id": incident_id,
                "ts": parsed_ts,
                "type": type_,
                "data": redacted_data,
                "audit_row": audit_row,
            })

    return PreparedImport(
        items=items,
        expected_count=len(items),
        skipped_count=skipped,
        duplicate_count=duplicates,
    )


def remove_raw_legacy_file(
    path: str | Path,
    *,
    archive_dir: str | Path | None = None,
) -> str | None:
    """Remove the raw legacy file from the app's data directory after verified cut-over.

    If `archive_dir` (or `CINIPAL_LEGACY_ARCHIVE_DIR`) is given, it must be outside the raw
    file's data directory; the file is moved there and chmod 0o000. Otherwise the raw file is
    unlinked so the app cannot read it.
    """
    raw = Path(path)
    if not raw.exists():
        return None
    target_dir = archive_dir or os.environ.get("CINIPAL_LEGACY_ARCHIVE_DIR", "").strip() or None
    if target_dir is not None:
        dest_dir = Path(target_dir).resolve()
        data_dir = raw.parent.resolve()
        if dest_dir == data_dir or dest_dir.is_relative_to(data_dir):
            raise ValueError("archive_dir must be outside the app's data directory")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{raw.name}.imported"
        shutil.move(str(raw), str(dest))
        os.chmod(dest, 0o000)
        if raw.exists():
            raise OSError(f"raw legacy file still exists after archive move: {raw}")
        return str(dest)

    raw.unlink()
    if raw.exists():
        raise OSError(f"raw legacy file still exists after unlink: {raw}")
    return None


def run_legacy_cutover(
    store,
    org_id: str,
    source: str,
    path: str | Path,
    *,
    prepare_fn: Callable[[str | Path, str], PreparedImport],
    persist_and_verify_fn: Callable[[Any, str, PreparedImport], tuple[int, int]],
    archive_dir: str | Path | None = None,
    mark_audit_import: bool = False,
) -> CutoverResult:
    """Execute one-time legacy state cut-over with redaction, count verification, and file removal.

    Cut-over is marked complete ONLY after:
    1. `prepare_fn` redacts and allow-lists all records before any DB write;
    2. `persist_and_verify_fn` persists idempotently and confirms `verified_count == expected_count`;
    3. `remove_raw_legacy_file` removes the raw file from the app's data directory.
    """
    if store_legacy.is_cutover_complete(store, org_id, source):
        return CutoverResult(source=source, status="already_completed")

    raw_path = Path(path)
    if not raw_path.is_file():
        return CutoverResult(source=source, status="missing")

    prepared = prepare_fn(raw_path, org_id)
    inserted_count, verified_count = persist_and_verify_fn(store, org_id, prepared)
    if verified_count != prepared.expected_count:
        raise LegacyImportVerificationError(
            f"cut-over count check failed for {source}: "
            f"expected={prepared.expected_count} verified={verified_count}"
        )

    archived_to = remove_raw_legacy_file(raw_path, archive_dir=archive_dir)
    store_legacy.mark_cutover_complete(
        store,
        org_id,
        source,
        expected_count=prepared.expected_count,
        imported_count=inserted_count,
        skipped_count=prepared.skipped_count,
        duplicate_count=prepared.duplicate_count,
        mark_audit_import=mark_audit_import,
    )
    return CutoverResult(
        source=source,
        status="completed",
        expected_count=prepared.expected_count,
        imported_count=inserted_count,
        verified_count=verified_count,
        skipped_count=prepared.skipped_count,
        duplicate_count=prepared.duplicate_count,
        archived_to=archived_to,
    )


def import_legacy_events(
    store,
    org_id: str,
    path: str | Path,
    *,
    archive_dir: str | Path | None = None,
    patterns: dict[str, bool] | None = None,
    verify_hook: Callable[[int, int, int], None] | None = None,
) -> CutoverResult:
    """Import legacy events.jsonl once with M06 redaction/allowlist, count check, and raw file removal."""

    def _prepare(p: str | Path, oid: str) -> PreparedImport:
        return prepare_legacy_events(p, oid, patterns=patterns)

    def _persist_and_verify(st, oid: str, prepared: PreparedImport) -> tuple[int, int]:
        return store_legacy.persist_and_verify_events(
            st,
            oid,
            prepared.items,
            expected_count=prepared.expected_count,
            verify_hook=verify_hook,
        )

    return run_legacy_cutover(
        store,
        org_id,
        EVENTS_SOURCE,
        path,
        prepare_fn=_prepare,
        persist_and_verify_fn=_persist_and_verify,
        archive_dir=archive_dir,
        mark_audit_import=True,
    )


# ---------- Shared redaction + cut-over helpers for M01-04 (drafts & judge state) ----------

def _redact_allowed_dict(
    raw: dict[str, Any],
    *,
    allowlist: frozenset[str],
    id_keys: frozenset[str],
    patterns: dict[str, bool] | None = None,
    preserve_sha_keys: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in allowlist or value is None:
            continue
        if isinstance(value, str):
            cleaned = value.replace("\x00", "")
            if key in preserve_sha_keys and (_SHA256_RE.fullmatch(cleaned) or cleaned == "new"):
                out[key] = cleaned
            else:
                out[key] = audit_redact.redact_text(
                    cleaned,
                    patterns=patterns,
                    skip_pii=(key in id_keys),
                )
        elif isinstance(value, (int, float, bool)):
            out[key] = value
    return out


def prepare_legacy_drafts(
    path: str | Path,
    org_id: str,
    *,
    patterns: dict[str, bool] | None = None,
) -> PreparedImport:
    """Read, filter to open drafts, and redact/allowlist runbook-drafts.json (D21 / M01-04)."""
    del org_id
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError("runbook-drafts.json root must be a JSON object")

    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    skipped = 0
    duplicates = 0
    for key, entry in raw.items():
        if not isinstance(entry, dict):
            skipped += 1
            continue
        if entry.get("state") != "open":
            skipped += 1
            continue
        draft_id = str(entry.get("id") or key).replace("\x00", "")
        if not draft_id:
            skipped += 1
            continue
        if draft_id in seen_ids:
            duplicates += 1
            continue
        seen_ids.add(draft_id)

        cleaned = _redact_allowed_dict(
            {**entry, "id": draft_id},
            allowlist=DRAFT_ALLOWLIST - {"incident"},
            id_keys=_DRAFT_ID_KEYS,
            patterns=patterns,
            preserve_sha_keys=frozenset({"base_sha"}),
        )
        raw_incident = entry.get("incident")
        if isinstance(raw_incident, dict):
            cleaned["incident"] = _redact_allowed_dict(
                raw_incident,
                allowlist=DRAFT_INCIDENT_ALLOWLIST,
                id_keys=_DRAFT_ID_KEYS,
                patterns=patterns,
            )
        items.append(cleaned)

    return PreparedImport(
        items=items,
        expected_count=len(items),
        skipped_count=skipped,
        duplicate_count=duplicates,
    )


def cutover_legacy_drafts(
    store,
    org_id: str,
    path: str | Path,
    *,
    persist_and_verify_fn: Callable[[Any, str, PreparedImport], tuple[int, int]],
    archive_dir: str | Path | None = None,
    patterns: dict[str, bool] | None = None,
) -> CutoverResult:
    """Cut over open drafts from runbook-drafts.json using M01-06 rules (for M01-04)."""
    return run_legacy_cutover(
        store,
        org_id,
        DRAFTS_SOURCE,
        path,
        prepare_fn=lambda p, oid: prepare_legacy_drafts(p, oid, patterns=patterns),
        persist_and_verify_fn=persist_and_verify_fn,
        archive_dir=archive_dir,
    )


def prepare_legacy_judge_state(
    path: str | Path,
    org_id: str,
    *,
    patterns: dict[str, bool] | None = None,
) -> PreparedImport:
    """Read and redact/allowlist judge-state.json (D21 / M01-04)."""
    del org_id
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError("judge-state.json root must be a JSON object")

    cleaned = _redact_allowed_dict(
        raw,
        allowlist=JUDGE_STATE_ALLOWLIST - {"running", "last_incident"},
        id_keys=_JUDGE_ID_KEYS,
        patterns=patterns,
    )
    for nested_key in ("running", "last_incident"):
        nested = raw.get(nested_key)
        if isinstance(nested, dict):
            cleaned[nested_key] = _redact_allowed_dict(
                nested,
                allowlist=JUDGE_INCIDENT_ALLOWLIST,
                id_keys=_JUDGE_ID_KEYS,
                patterns=patterns,
            )
    return PreparedImport(items=[cleaned], expected_count=1)


def cutover_legacy_judge_state(
    store,
    org_id: str,
    path: str | Path,
    *,
    persist_and_verify_fn: Callable[[Any, str, PreparedImport], tuple[int, int]],
    archive_dir: str | Path | None = None,
    patterns: dict[str, bool] | None = None,
) -> CutoverResult:
    """Cut over judge-state.json using M01-06 rules (for M01-04)."""
    return run_legacy_cutover(
        store,
        org_id,
        JUDGE_STATE_SOURCE,
        path,
        prepare_fn=lambda p, oid: prepare_legacy_judge_state(p, oid, patterns=patterns),
        persist_and_verify_fn=persist_and_verify_fn,
        archive_dir=archive_dir,
    )
