"""Repository functions for the workers and incident_state scratchpad tables (M15-04)."""

import copy
import uuid

from psycopg.types.json import Jsonb

from .db import now_utc, to_iso

MITIGATION_STATUSES: tuple[str, ...] = (
    "none",
    "proposed",
    "approved",
    "applied",
    "verified",
    "failed",
)


def _norm_worker(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "role": row["role"],
        "channel_id": row["channel_id"],
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
    }


def _norm_state(row: dict) -> dict:
    return {
        "incident_id": row["incident_id"],
        "org_id": str(row["org_id"]),
        "worker_id": str(row["worker_id"]),
        "updated_at": to_iso(row["updated_at"]) if row.get("updated_at") is not None else None,
        "impact": row.get("impact") or "",
        "conclusions": copy.deepcopy(row.get("conclusions") or []),
        "mitigation_status": row.get("mitigation_status") or "none",
        "mitigation_citations": list(row.get("mitigation_citations") or []),
        "remaining_risk": copy.deepcopy(row.get("remaining_risk") or []),
        "evidence": list(row.get("evidence") or []),
    }


def ensure_worker(store, org_id: str, channel_id: str, *, role: str = "incident") -> dict:
    if role != "incident":
        raise ValueError(f"unsupported worker role: {role!r}")
    ts = now_utc()
    if store.is_memory:
        with store.db.lock:
            key = (org_id, role, channel_id)
            existing = store.db.workers.get(key)
            if existing is not None:
                return _norm_worker(existing)
            row = {
                "id": str(uuid.uuid4()),
                "org_id": org_id,
                "role": role,
                "channel_id": channel_id,
                "created_at": ts,
            }
            store.db.workers[key] = row
            return _norm_worker(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO workers (org_id, role, channel_id, created_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (org_id, role, channel_id) DO UPDATE SET
                channel_id = EXCLUDED.channel_id
            RETURNING id, org_id, role, channel_id, created_at
            """,
            (org_id, role, channel_id, ts),
        ).fetchone()
    return _norm_worker(row)


def get_incident_state(store, org_id: str, incident_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.incident_state.get((org_id, incident_id))
            return _norm_state(row) if row is not None else None

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT incident_id, org_id, worker_id, updated_at, impact, conclusions,
                   mitigation_status, mitigation_citations, remaining_risk, evidence
            FROM incident_state
            WHERE org_id = %s AND incident_id = %s
            """,
            (org_id, incident_id),
        ).fetchone()
    return _norm_state(row) if row is not None else None


def upsert_incident_state(
    store,
    org_id: str,
    incident_id: str,
    *,
    worker_id: str,
    impact: str = "",
    conclusions: list[dict] | None = None,
    mitigation_status: str = "none",
    mitigation_citations: list[str] | None = None,
    remaining_risk: list[dict] | None = None,
    evidence: list[str] | None = None,
) -> dict:
    if mitigation_status not in MITIGATION_STATUSES:
        raise ValueError(f"invalid mitigation_status: {mitigation_status!r}")
    ts = now_utc()
    conclusions_val = copy.deepcopy(conclusions or [])
    mitigation_cites_val = list(mitigation_citations or [])
    remaining_risk_val = copy.deepcopy(remaining_risk or [])
    evidence_val = list(evidence or [])

    if store.is_memory:
        with store.db.lock:
            row = {
                "incident_id": incident_id,
                "org_id": org_id,
                "worker_id": worker_id,
                "updated_at": ts,
                "impact": impact or "",
                "conclusions": conclusions_val,
                "mitigation_status": mitigation_status,
                "mitigation_citations": mitigation_cites_val,
                "remaining_risk": remaining_risk_val,
                "evidence": evidence_val,
            }
            store.db.incident_state[(org_id, incident_id)] = row
            return _norm_state(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO incident_state (
                incident_id, org_id, worker_id, updated_at, impact, conclusions,
                mitigation_status, mitigation_citations, remaining_risk, evidence
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, incident_id) DO UPDATE SET
                worker_id = EXCLUDED.worker_id,
                updated_at = EXCLUDED.updated_at,
                impact = EXCLUDED.impact,
                conclusions = EXCLUDED.conclusions,
                mitigation_status = EXCLUDED.mitigation_status,
                mitigation_citations = EXCLUDED.mitigation_citations,
                remaining_risk = EXCLUDED.remaining_risk,
                evidence = EXCLUDED.evidence
            RETURNING incident_id, org_id, worker_id, updated_at, impact, conclusions,
                      mitigation_status, mitigation_citations, remaining_risk, evidence
            """,
            (
                incident_id,
                org_id,
                worker_id,
                ts,
                impact or "",
                Jsonb(conclusions_val),
                mitigation_status,
                Jsonb(mitigation_cites_val),
                Jsonb(remaining_risk_val),
                Jsonb(evidence_val),
            ),
        ).fetchone()
    return _norm_state(row)
