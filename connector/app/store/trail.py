"""Redacted reasoning records and their audit-safe read-tool metadata."""

import copy
import uuid

from psycopg.types.json import Jsonb

from ..audit_redact import load_redaction_patterns, redact_text
from .db import now_utc
from .ledger import list_turn_evidence_metadata


def record_investigation_trail(
    store, org_id: str, turn_id: str, incident_id: str, investigation_id: str, result: dict,
    *, citation_ids: list[str | None], verified: bool,
) -> tuple[str, list[str]]:
    evidence = list_turn_evidence_metadata(store, org_id, {(investigation_id, turn_id)})
    evidence_ids = [row["evidence_id"] for row in evidence]
    known_ids = set(evidence_ids)
    patterns = load_redaction_patterns(required=True)

    def clean(value, *, opaque=False):
        if isinstance(value, str):
            return redact_text(value, patterns=patterns, skip_pii=opaque)
        if isinstance(value, list):
            return [clean(item, opaque=opaque) for item in value if isinstance(item, str)]
        return ""

    trail_id = uuid.uuid5(uuid.UUID(org_id), f"{investigation_id}:{turn_id}")
    created_at = now_utc()
    rows = []

    def append(row_kind, status="", reason="", **payload):
        position = len(rows)
        rows.append({
            "id": str(uuid.uuid5(trail_id, str(position))),
            "trail_id": str(trail_id),
            "org_id": org_id,
            "turn_id": turn_id,
            "incident_id": incident_id,
            "investigation_id": investigation_id,
            "kind": row_kind,
            "status": clean(status),
            "reason": clean(reason),
            "payload": {key: clean(value, opaque=key in ("evidence_id", "ts")) if not isinstance(value, bool)
                        else value for key, value in payload.items()},
            "position": position,
            "created_at": created_at,
        })

    for item in result.get("hypotheses") or []:
        append("hypothesis", item.get("status"), item.get("reason"),
               component=item.get("component"), statement=item.get("statement"),
               evidence_refs=item.get("evidence_refs") or [])

    cited = set()
    for index, item in enumerate(result.get("evidence") or []):
        candidate = citation_ids[index] if index < len(citation_ids) else None
        link = {}
        if candidate in known_ids:
            cited.add(candidate)
            link["evidence_id"] = candidate
        append("evidence", reference=item.get("id") or str(index), query=item.get("query"),
               kind=item.get("kind"), ts=item.get("ts"), **link)
    for row in evidence:
        if row["evidence_id"] not in cited:
            append("evidence", evidence_id=row["evidence_id"], query=row["query"], tool=row["tool"])

    for item in result.get("ruled_out") or []:
        append("ruled_out", "ruled_out", item.get("why"),
               component=item.get("component"), evidence_refs=item.get("evidence_refs") or [])
    diagnosis = result.get("root_cause") or {}
    append("diagnosis", result.get("confidence"), diagnosis.get("summary"),
           component=diagnosis.get("component"), trigger_component=diagnosis.get("trigger_component"),
           fix_action=(result.get("fix") or {}).get("action"), verified=verified)

    fix = result.get("fix") or {}
    if fix.get("action") not in (None, "none"):
        append("proposal", reason=fix.get("reason"), action=fix["action"],
               would_worsen=fix.get("would_worsen"), evidence_refs=fix.get("evidence_refs") or [])
    if store.is_memory:
        with store.db.lock:
            if not any(row["trail_id"] == str(trail_id) for row in store.db.investigation_trail):
                store.db.investigation_trail.extend(rows)
    else:
        with store.connection() as conn, conn.transaction():
            for row in rows:
                conn.execute(
                    """
                    INSERT INTO investigation_trail (
                        id, trail_id, org_id, turn_id, incident_id, investigation_id, kind,
                        status, reason, payload, position, created_at
                    ) VALUES (
                        %(id)s, %(trail_id)s, %(org_id)s, %(turn_id)s, %(incident_id)s, %(investigation_id)s,
                        %(kind)s, %(status)s, %(reason)s, %(payload)s, %(position)s, %(created_at)s
                    ) ON CONFLICT (id) DO NOTHING
                    """,
                    {**row, "payload": Jsonb(row["payload"])},
                )
    return str(trail_id), evidence_ids


def get_investigation_trail(store, org_id: str, incident_id: str | None, *, investigation_id=None) -> dict:
    if store.is_memory:
        with store.db.lock:
            rows = [copy.deepcopy(row) for row in store.db.investigation_trail
                    if row["org_id"] == org_id and (row["investigation_id"] == investigation_id
                    if investigation_id is not None else row["incident_id"] == incident_id)]
        rows.sort(key=lambda row: (row["created_at"], row["trail_id"], row["position"]))
    else:
        with store.connection() as conn:
            rows = conn.execute(
                """
                SELECT id::text AS id, trail_id::text AS trail_id, org_id::text AS org_id, turn_id,
                       incident_id, investigation_id::text AS investigation_id, kind, status, reason,
                       payload, position, created_at
                FROM investigation_trail WHERE org_id = %s
                    AND CASE WHEN %s::uuid IS NULL THEN incident_id = %s ELSE investigation_id = %s::uuid END
                ORDER BY created_at, trail_id, position
                """,
                (org_id, investigation_id, incident_id, investigation_id),
            ).fetchall()
    turns = {(row["investigation_id"], row["turn_id"]) for row in rows}
    evidence = list_turn_evidence_metadata(store, org_id, turns)
    for item in evidence:
        item["query"] = redact_text(item["query"])
    return {"trail": rows, "evidence": evidence}
