"""Repository functions and validators for the M07-01 hypothesis ledger."""

import copy
import hashlib
import json
import uuid
from typing import Iterable

from psycopg.types.json import Jsonb

from ..audit_redact import redact_text
from .db import now_utc
from .ledger import CITATION_KINDS
from .retention import strip_raw

CANDIDATE_COMPONENTS: tuple[str, ...] = (
    "price-cache",
    "price-import",
    "supplier-sync",
    "database",
    "feature-flags",
    "order-queue",
    "payment-webhook",
    "orders-api",
)

HYPOTHESIS_STATUSES: tuple[str, ...] = (
    "open",
    "confirmed",
    "ruled_out",
    "traced_downstream",
)

HYPOTHESIS_EVIDENCE_ROLES: tuple[str, ...] = (
    "supports",
    "eliminates",
)

ROOT_CAUSE_STATUSES: tuple[str, ...] = (
    "confirmed",
    "traced_downstream",
)


class HypothesisValidationError(ValueError):
    """Raised when a hypothesis or hypothesis set violates M07-01 ledger rules."""


def _sha256_json(obj) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _validate_component(component: str) -> str:
    if not isinstance(component, str) or component not in CANDIDATE_COMPONENTS:
        raise HypothesisValidationError(f"invalid candidate_component: {component!r}")
    return component


def _validate_status(status: str) -> str:
    if not isinstance(status, str) or status not in HYPOTHESIS_STATUSES:
        raise HypothesisValidationError(f"invalid hypothesis status: {status!r}")
    return status


def _validate_role(role: str) -> str:
    if not isinstance(role, str) or role not in HYPOTHESIS_EVIDENCE_ROLES:
        raise HypothesisValidationError(f"invalid hypothesis_evidence role: {role!r}")
    return role


def _normalize_evidence_refs(refs) -> list[str]:
    if refs is None:
        return []
    if not isinstance(refs, list):
        raise HypothesisValidationError("evidence_refs must be a list of non-empty strings")
    out: list[str] = []
    seen: set[str] = set()
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            raise HypothesisValidationError("evidence_refs entries must be non-empty strings")
        cleaned = ref.strip()
        if cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def validate_hypothesis(item: dict) -> dict:
    """Validate and normalize a single candidate hypothesis dictionary."""
    if not isinstance(item, dict):
        raise HypothesisValidationError("hypothesis must be an object")
    raw_component = item.get("candidate_component")
    if raw_component is None:
        raw_component = item.get("component")
    component = _validate_component(raw_component)

    statement = item.get("statement")
    if not isinstance(statement, str) or not statement.strip():
        raise HypothesisValidationError("hypothesis statement must be a non-empty string")

    status = _validate_status(item.get("status"))

    raw_reason = item.get("status_reason")
    if raw_reason is None:
        raw_reason = item.get("reason", "")
    if not isinstance(raw_reason, str):
        raise HypothesisValidationError("hypothesis reason must be a string")

    evidence_refs = _normalize_evidence_refs(item.get("evidence_refs"))
    if status == "ruled_out" and not evidence_refs:
        raise HypothesisValidationError(
            f"ruled_out hypothesis for {component!r} must include at least one evidence_refs entry"
        )

    return {
        "candidate_component": component,
        "statement": statement.strip(),
        "status": status,
        "status_reason": raw_reason.strip(),
        "evidence_refs": evidence_refs,
    }


def validate_hypotheses(
    items: list[dict],
    *,
    root_cause: dict | None = None,
    require_non_empty: bool = True,
) -> list[dict]:
    """Validate a list of candidate hypotheses against M07-01 status and root-cause rules."""
    if not isinstance(items, list):
        raise HypothesisValidationError("hypotheses must be a list")
    if require_non_empty and not items:
        raise HypothesisValidationError("hypotheses must contain at least one candidate")

    normalized = [validate_hypothesis(item) for item in items]

    if isinstance(root_cause, dict) and root_cause.get("component"):
        rc_component = root_cause.get("component")
        rc_trigger = root_cause.get("trigger_component")
        winners = [h for h in normalized if h["status"] in ROOT_CAUSE_STATUSES]
        if len(winners) != 1:
            raise HypothesisValidationError(
                f"expected exactly one confirmed or traced_downstream hypothesis when root_cause is set, "
                f"found {len(winners)}"
            )
        winner = winners[0]
        if winner["status"] == "confirmed":
            if winner["candidate_component"] != rc_component:
                raise HypothesisValidationError(
                    f"confirmed hypothesis component {winner['candidate_component']!r} "
                    f"does not match root_cause.component {rc_component!r}"
                )
        else:  # traced_downstream
            allowed = {c for c in (rc_component, rc_trigger) if c}
            if winner["candidate_component"] not in allowed:
                raise HypothesisValidationError(
                    f"traced_downstream hypothesis component {winner['candidate_component']!r} "
                    f"does not match root_cause ({rc_component!r} / {rc_trigger!r})"
                )

    return normalized


def _norm_hypothesis(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "candidate_component": str(row["candidate_component"]),
        "statement": row["statement"],
        "status": str(row["status"]),
        "status_reason": row["status_reason"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _norm_hypothesis_evidence(row: dict) -> dict:
    return {
        "org_id": str(row["org_id"]),
        "hypothesis_id": str(row["hypothesis_id"]),
        "evidence_id": str(row["evidence_id"]),
        "role": str(row["role"]),
        "created_at": row["created_at"],
    }


def _norm_status_history(row: dict) -> dict:
    return {
        "id": int(row["id"]),
        "org_id": str(row["org_id"]),
        "hypothesis_id": str(row["hypothesis_id"]),
        "from_status": str(row["from_status"]) if row.get("from_status") is not None else None,
        "to_status": str(row["to_status"]),
        "reason": row["reason"],
        "changed_at": row["changed_at"],
    }


def _norm_evidence_row(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "source": row["source"],
        "query_text": row["query_text"],
        "range_start": row["range_start"],
        "range_end": row["range_end"],
        "result_hash": row["result_hash"],
        "result": copy.deepcopy(row["result"]) if row["result"] is not None else {},
        "created_at": row["created_at"],
    }


def _validate_evidence_links(evidence_links: Iterable[tuple[str, str]] | None) -> list[tuple[str, str]]:
    if not evidence_links:
        return []
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pair in evidence_links:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise HypothesisValidationError("each evidence_links entry must be (evidence_id, role)")
        ev_id, role = pair
        if not isinstance(ev_id, str) or not ev_id.strip():
            raise HypothesisValidationError("evidence_id must be a non-empty string")
        _validate_role(role)
        key = (ev_id.strip(), role)
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def create_hypothesis(
    store,
    org_id: str,
    investigation_id: str,
    *,
    candidate_component: str,
    statement: str,
    status: str = "open",
    status_reason: str = "",
    evidence_links: Iterable[tuple[str, str]] | None = None,
) -> dict:
    """Create a hypothesis row, its initial status history entry, and optional evidence links."""
    component = _validate_component(candidate_component)
    if not isinstance(statement, str) or not statement.strip():
        raise HypothesisValidationError("hypothesis statement must be a non-empty string")
    status_val = _validate_status(status)
    if not isinstance(status_reason, str):
        raise HypothesisValidationError("status_reason must be a string")
    links = _validate_evidence_links(evidence_links)
    if status_val == "ruled_out" and not any(role == "eliminates" for _, role in links):
        raise HypothesisValidationError(
            "ruled_out hypothesis must have at least one 'eliminates' evidence link"
        )

    hyp_id = str(uuid.uuid4())
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            inv = store.db.investigations.get(investigation_id)
            if not inv or inv["org_id"] != org_id:
                raise KeyError(f"investigation not found: {investigation_id}")
            row = {
                "id": hyp_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "candidate_component": component,
                "statement": statement.strip(),
                "status": status_val,
                "status_reason": status_reason.strip(),
                "created_at": now,
                "updated_at": now,
            }
            store.db.hypotheses[hyp_id] = row
            store.db.hypothesis_status_history.append({
                "id": store.db.next_hypothesis_history_id(),
                "org_id": org_id,
                "hypothesis_id": hyp_id,
                "from_status": None,
                "to_status": status_val,
                "reason": status_reason.strip(),
                "changed_at": now,
            })
            for ev_id, role in links:
                store.db.hypothesis_evidence[(hyp_id, ev_id, role)] = {
                    "org_id": org_id,
                    "hypothesis_id": hyp_id,
                    "evidence_id": ev_id,
                    "role": role,
                    "created_at": now,
                }
            return _norm_hypothesis(row)

    with store.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                INSERT INTO hypotheses (
                    id, org_id, investigation_id, candidate_component,
                    statement, status, status_reason, created_at, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, org_id, investigation_id, candidate_component,
                          statement, status, status_reason, created_at, updated_at
                """,
                (
                    hyp_id,
                    org_id,
                    investigation_id,
                    component,
                    statement.strip(),
                    status_val,
                    status_reason.strip(),
                    now,
                    now,
                ),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO hypothesis_status_history (
                    org_id, hypothesis_id, from_status, to_status, reason, changed_at
                )
                VALUES (%s, %s, NULL, %s, %s, %s)
                """,
                (org_id, hyp_id, status_val, status_reason.strip(), now),
            )
            for ev_id, role in links:
                conn.execute(
                    """
                    INSERT INTO hypothesis_evidence (org_id, hypothesis_id, evidence_id, role, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (hypothesis_id, evidence_id, role) DO NOTHING
                    """,
                    (org_id, hyp_id, ev_id, role, now),
                )
    return _norm_hypothesis(row)


def update_hypothesis_status(
    store,
    org_id: str,
    hypothesis_id: str,
    *,
    status: str,
    reason: str = "",
    evidence_links: Iterable[tuple[str, str]] | None = None,
) -> dict:
    """Transition a hypothesis status and append a timestamped status-history record."""
    next_status = _validate_status(status)
    if not isinstance(reason, str):
        raise HypothesisValidationError("reason must be a string")
    links = _validate_evidence_links(evidence_links)
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            row = store.db.hypotheses.get(hypothesis_id)
            if not row or row["org_id"] != org_id:
                raise KeyError(f"hypothesis not found: {hypothesis_id}")
            if next_status == "ruled_out":
                has_existing = any(
                    r["org_id"] == org_id
                    and r["hypothesis_id"] == hypothesis_id
                    and r["role"] == "eliminates"
                    for r in store.db.hypothesis_evidence.values()
                )
                has_new = any(role == "eliminates" for _, role in links)
                if not (has_existing or has_new):
                    raise HypothesisValidationError(
                        "ruled_out hypothesis must have at least one 'eliminates' evidence link"
                    )
            prev_status = row["status"]
            row["status"] = next_status
            row["status_reason"] = reason.strip()
            row["updated_at"] = now
            for ev_id, role in links:
                store.db.hypothesis_evidence[(hypothesis_id, ev_id, role)] = {
                    "org_id": org_id,
                    "hypothesis_id": hypothesis_id,
                    "evidence_id": ev_id,
                    "role": role,
                    "created_at": now,
                }
            store.db.hypothesis_status_history.append({
                "id": store.db.next_hypothesis_history_id(),
                "org_id": org_id,
                "hypothesis_id": hypothesis_id,
                "from_status": prev_status,
                "to_status": next_status,
                "reason": reason.strip(),
                "changed_at": now,
            })
            return _norm_hypothesis(row)

    with store.connection() as conn:
        with conn.transaction():
            current = conn.execute(
                """
                SELECT id, org_id, status
                FROM hypotheses
                WHERE org_id = %s AND id = %s
                FOR UPDATE
                """,
                (org_id, hypothesis_id),
            ).fetchone()
            if not current:
                raise KeyError(f"hypothesis not found: {hypothesis_id}")
            if next_status == "ruled_out":
                existing = conn.execute(
                    """
                    SELECT 1 FROM hypothesis_evidence
                    WHERE org_id = %s AND hypothesis_id = %s AND role = 'eliminates'
                    LIMIT 1
                    """,
                    (org_id, hypothesis_id),
                ).fetchone()
                has_new = any(role == "eliminates" for _, role in links)
                if not (existing or has_new):
                    raise HypothesisValidationError(
                        "ruled_out hypothesis must have at least one 'eliminates' evidence link"
                    )
            for ev_id, role in links:
                conn.execute(
                    """
                    INSERT INTO hypothesis_evidence (org_id, hypothesis_id, evidence_id, role, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (hypothesis_id, evidence_id, role) DO NOTHING
                    """,
                    (org_id, hypothesis_id, ev_id, role, now),
                )
            updated = conn.execute(
                """
                UPDATE hypotheses
                SET status = %s, status_reason = %s, updated_at = %s
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, investigation_id, candidate_component,
                          statement, status, status_reason, created_at, updated_at
                """,
                (next_status, reason.strip(), now, org_id, hypothesis_id),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO hypothesis_status_history (
                    org_id, hypothesis_id, from_status, to_status, reason, changed_at
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (org_id, hypothesis_id, current["status"], next_status, reason.strip(), now),
            )
    return _norm_hypothesis(updated)


def link_evidence(
    store,
    org_id: str,
    hypothesis_id: str,
    evidence_id: str,
    role: str,
) -> dict:
    """Link a shared evidence row to a hypothesis with role 'supports' or 'eliminates'."""
    _validate_role(role)
    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise HypothesisValidationError("evidence_id must be a non-empty string")
    ev_id = evidence_id.strip()
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            hyp = store.db.hypotheses.get(hypothesis_id)
            if not hyp or hyp["org_id"] != org_id:
                raise KeyError(f"hypothesis not found: {hypothesis_id}")
            key = (hypothesis_id, ev_id, role)
            existing = store.db.hypothesis_evidence.get(key)
            if existing:
                return _norm_hypothesis_evidence(existing)
            row = {
                "org_id": org_id,
                "hypothesis_id": hypothesis_id,
                "evidence_id": ev_id,
                "role": role,
                "created_at": now,
            }
            store.db.hypothesis_evidence[key] = row
            return _norm_hypothesis_evidence(row)

    with store.connection() as conn:
        with conn.transaction():
            hyp = conn.execute(
                "SELECT id FROM hypotheses WHERE org_id = %s AND id = %s",
                (org_id, hypothesis_id),
            ).fetchone()
            if not hyp:
                raise KeyError(f"hypothesis not found: {hypothesis_id}")
            conn.execute(
                """
                INSERT INTO hypothesis_evidence (org_id, hypothesis_id, evidence_id, role, created_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (hypothesis_id, evidence_id, role) DO NOTHING
                """,
                (org_id, hypothesis_id, ev_id, role, now),
            )
            row = conn.execute(
                """
                SELECT org_id, hypothesis_id, evidence_id, role, created_at
                FROM hypothesis_evidence
                WHERE org_id = %s AND hypothesis_id = %s AND evidence_id = %s AND role = %s
                """,
                (org_id, hypothesis_id, ev_id, role),
            ).fetchone()
    return _norm_hypothesis_evidence(row)


def get_hypothesis(store, org_id: str, hypothesis_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.hypotheses.get(hypothesis_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_hypothesis(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, candidate_component,
                   statement, status, status_reason, created_at, updated_at
            FROM hypotheses
            WHERE org_id = %s AND id = %s
            """,
            (org_id, hypothesis_id),
        ).fetchone()
    return _norm_hypothesis(row) if row else None


def list_hypotheses(
    store,
    org_id: str,
    investigation_id: str,
    *,
    status: str | None = None,
) -> list[dict]:
    if status is not None:
        _validate_status(status)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_hypothesis(r)
                for r in store.db.hypotheses.values()
                if r["org_id"] == org_id
                and r["investigation_id"] == investigation_id
                and (status is None or r["status"] == status)
            ]
            rows.sort(key=lambda r: (r["created_at"], r["id"]))
            return rows

    clauses = ["org_id = %s", "investigation_id = %s"]
    params: list = [org_id, investigation_id]
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    sql = (
        "SELECT id, org_id, investigation_id, candidate_component, "
        "statement, status, status_reason, created_at, updated_at "
        f"FROM hypotheses WHERE {' AND '.join(clauses)} ORDER BY created_at ASC, id ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_hypothesis(r) for r in rows]


def investigation_evidence_links(store, org_id: str, investigation_id: str) -> dict[str, list[str]]:
    links: dict[str, list[str]] = {}
    if store.is_memory:
        with store.db.lock:
            ids = {h["id"] for h in store.db.hypotheses.values()
                   if h["org_id"] == org_id and h["investigation_id"] == investigation_id}
            rows = [r for r in store.db.hypothesis_evidence.values() if r["hypothesis_id"] in ids]
    else:
        with store.connection() as conn:
            rows = conn.execute("""SELECT e.hypothesis_id, e.evidence_id FROM hypothesis_evidence e
                                    JOIN hypotheses h ON h.org_id = e.org_id AND h.id = e.hypothesis_id
                                    WHERE h.org_id = %s AND h.investigation_id = %s
                                    ORDER BY e.created_at, e.evidence_id""", (org_id, investigation_id)).fetchall()
    for row in rows:
        linked = links.setdefault(str(row["hypothesis_id"]), [])
        if str(row["evidence_id"]) not in linked:
            linked.append(str(row["evidence_id"]))
    return links


def list_hypothesis_evidence(
    store,
    org_id: str,
    hypothesis_id: str,
    *,
    role: str | None = None,
) -> list[dict]:
    if role is not None:
        _validate_role(role)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_hypothesis_evidence(r)
                for r in store.db.hypothesis_evidence.values()
                if r["org_id"] == org_id
                and r["hypothesis_id"] == hypothesis_id
                and (role is None or r["role"] == role)
            ]
            rows.sort(key=lambda r: (r["created_at"], r["evidence_id"], r["role"]))
            return rows

    clauses = ["org_id = %s", "hypothesis_id = %s"]
    params: list = [org_id, hypothesis_id]
    if role is not None:
        clauses.append("role = %s")
        params.append(role)
    sql = (
        "SELECT org_id, hypothesis_id, evidence_id, role, created_at "
        f"FROM hypothesis_evidence WHERE {' AND '.join(clauses)} "
        "ORDER BY created_at ASC, evidence_id ASC, role ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_hypothesis_evidence(r) for r in rows]


def list_status_history(store, org_id: str, hypothesis_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return [
                _norm_status_history(r)
                for r in store.db.hypothesis_status_history
                if r["org_id"] == org_id and r["hypothesis_id"] == hypothesis_id
            ]
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, hypothesis_id, from_status, to_status, reason, changed_at
            FROM hypothesis_status_history
            WHERE org_id = %s AND hypothesis_id = %s
            ORDER BY changed_at ASC, id ASC
            """,
            (org_id, hypothesis_id),
        ).fetchall()
    return [_norm_status_history(r) for r in rows]


def _evidence_source(item: dict) -> str:
    kind = item.get("kind")
    if kind == "log":
        return "loki"
    if kind == "metric":
        return "prom"
    if kind in CITATION_KINDS:
        return kind
    return "investigate"


def record_investigate_result(
    store,
    org_id: str,
    investigation_id: str,
    body: dict,
    *,
    step_run_id: str | None = None,
    citation_sources: list[dict | None] | None = None,
) -> dict:
    """Persist the investigate result, evidence rows, and hypothesis ledger in one transaction.

    Validates `body["hypotheses"]` (when present) before writing anything so invalid
    results never leave partial rows behind.
    """
    body_val = copy.deepcopy(body) if isinstance(body, dict) else {}
    raw_hypotheses = body_val.get("hypotheses")
    validated_hypotheses: list[dict] = []
    if raw_hypotheses is not None:
        validated_hypotheses = validate_hypotheses(
            raw_hypotheses,
            root_cause=body_val.get("root_cause"),
            require_non_empty=True,
        )

    raw_evidence = [e for e in (body_val.get("evidence") or []) if isinstance(e, dict)]
    for item in raw_evidence:
        for key in ("query", "excerpt"):
            if isinstance(item.get(key), str):
                item[key] = redact_text(item[key])
        item.pop("source_url", None)
        if item.get("kind") in CITATION_KINDS:
            item["status"] = "available" if item["kind"] in ("log", "metric") else "unavailable"
    sources = citation_sources or []
    now = now_utc()

    def citation_values(idx, item):
        source = sources[idx] if idx < len(sources) else None
        result = copy.deepcopy(item)
        if source and source.get("source_url"):
            result["source_url"] = source["source_url"]
        return (
            source["source"] if source else _evidence_source(item),
            str(item.get("query") or ""),
            source["range_start"] if source else None,
            source["range_end"] if source else None,
            source["result_hash"] if source else _sha256_json(item),
            result,
        )

    if store.is_memory:
        with store.db.lock:
            inv = store.db.investigations.get(investigation_id)
            if not inv or inv["org_id"] != org_id:
                raise KeyError(f"investigation not found: {investigation_id}")

            inv["updated_at"] = now

            store.db.ledger_entries.append({
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": step_run_id,
                "kind": "analysis",
                "payload": {"turn": "investigate", "result": copy.deepcopy(body_val)},
                "created_at": now,
            })

            ref_map: dict[str, str] = {}
            inserted_evidence: list[dict] = []
            for idx, item in enumerate(raw_evidence):
                item_id = item.get("id")
                existing_ev = None
                if item.get("kind") not in CITATION_KINDS and isinstance(item_id, str) and item_id.strip() in store.db.evidence:
                    cand = store.db.evidence[item_id.strip()]
                    if cand["org_id"] == org_id and cand["investigation_id"] == investigation_id:
                        existing_ev = cand
                if existing_ev is not None:
                    ev_id = existing_ev["id"]
                    inserted_evidence.append(_norm_evidence_row(existing_ev))
                else:
                    ev_id = str(uuid.uuid4())
                    src, qtext, start, end, rhash, citation = citation_values(idx, item)
                    ev_row = {
                        "id": ev_id,
                        "org_id": org_id,
                        "investigation_id": investigation_id,
                        "source": src,
                        "query_text": qtext,
                        "range_start": start,
                        "range_end": end,
                        "result_hash": rhash,
                        "result": citation,
                        "created_at": now,
                    }
                    store.db.evidence[ev_id] = ev_row
                    store.db.ledger_entries.append({
                        "id": store.db.next_ledger_id(),
                        "org_id": org_id,
                        "investigation_id": investigation_id,
                        "step_run_id": step_run_id,
                        "kind": "evidence",
                        "payload": {
                            "evidence_id": ev_id,
                            "source": src,
                            "query_text": qtext,
                            "result_hash": rhash,
                        },
                        "created_at": now,
                    })
                    inserted_evidence.append(_norm_evidence_row(ev_row))
                ref_map[str(idx)] = ev_id
                if isinstance(item_id, str) and item_id.strip():
                    ref_map[item_id.strip()] = ev_id

            summary_ev_id = str(uuid.uuid4())
            summary_hash = _sha256_json(body_val)
            summary_row = {
                "id": summary_ev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "source": "investigate",
                "query_text": "",
                "range_start": None,
                "range_end": None,
                "result_hash": summary_hash,
                "result": strip_raw(body_val),
                "created_at": now,
            }
            store.db.evidence[summary_ev_id] = summary_row
            store.db.ledger_entries.append({
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": step_run_id,
                "kind": "evidence",
                "payload": {
                    "evidence_id": summary_ev_id,
                    "source": "investigate",
                    "query_text": "",
                    "result_hash": summary_hash,
                },
                "created_at": now,
            })

            inserted_hypotheses: list[dict] = []
            inserted_links: list[dict] = []
            for h in validated_hypotheses:
                hyp_id = str(uuid.uuid4())
                h_row = {
                    "id": hyp_id,
                    "org_id": org_id,
                    "investigation_id": investigation_id,
                    "candidate_component": h["candidate_component"],
                    "statement": h["statement"],
                    "status": h["status"],
                    "status_reason": h["status_reason"],
                    "created_at": now,
                    "updated_at": now,
                }
                store.db.hypotheses[hyp_id] = h_row
                store.db.hypothesis_status_history.append({
                    "id": store.db.next_hypothesis_history_id(),
                    "org_id": org_id,
                    "hypothesis_id": hyp_id,
                    "from_status": None,
                    "to_status": h["status"],
                    "reason": h["status_reason"],
                    "changed_at": now,
                })
                inserted_hypotheses.append(_norm_hypothesis(h_row))

                role = "eliminates" if h["status"] == "ruled_out" else "supports"
                for ref in h["evidence_refs"]:
                    resolved_id = ref_map.get(ref)
                    if resolved_id is None and ref in store.db.evidence:
                        cand = store.db.evidence[ref]
                        if cand["org_id"] == org_id and cand["investigation_id"] == investigation_id:
                            resolved_id = cand["id"]
                    if resolved_id is None:
                        resolved_id = str(uuid.uuid4())
                        rhash = _sha256_json({"ref": ref})
                        ref_ev = {
                            "id": resolved_id,
                            "org_id": org_id,
                            "investigation_id": investigation_id,
                            "source": "investigate_ref",
                            "query_text": ref,
                            "range_start": None,
                            "range_end": None,
                            "result_hash": rhash,
                            "result": {"ref": ref},
                            "created_at": now,
                        }
                        store.db.evidence[resolved_id] = ref_ev
                        store.db.ledger_entries.append({
                            "id": store.db.next_ledger_id(),
                            "org_id": org_id,
                            "investigation_id": investigation_id,
                            "step_run_id": step_run_id,
                            "kind": "evidence",
                            "payload": {
                                "evidence_id": resolved_id,
                                "source": "investigate_ref",
                                "query_text": ref,
                                "result_hash": rhash,
                            },
                            "created_at": now,
                        })
                        ref_map[ref] = resolved_id
                    link_row = {
                        "org_id": org_id,
                        "hypothesis_id": hyp_id,
                        "evidence_id": resolved_id,
                        "role": role,
                        "created_at": now,
                    }
                    store.db.hypothesis_evidence[(hyp_id, resolved_id, role)] = link_row
                    inserted_links.append(_norm_hypothesis_evidence(link_row))

            return {
                "summary_evidence": _norm_evidence_row(summary_row),
                "evidence": inserted_evidence,
                "hypotheses": inserted_hypotheses,
                "hypothesis_evidence": inserted_links,
            }

    with store.connection() as conn:
        with conn.transaction():
            inv_row = conn.execute(
                """
                UPDATE investigations
                SET updated_at = %s
                WHERE org_id = %s AND id = %s
                RETURNING id
                """,
                (now, org_id, investigation_id),
            ).fetchone()
            if not inv_row:
                raise KeyError(f"investigation not found: {investigation_id}")

            conn.execute(
                """
                INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload, created_at)
                VALUES (%s, %s, %s, 'analysis', %s, %s)
                """,
                (
                    org_id,
                    investigation_id,
                    step_run_id,
                    Jsonb({"turn": "investigate", "result": body_val}),
                    now,
                ),
            )

            ref_map = {}
            inserted_evidence = []
            for idx, item in enumerate(raw_evidence):
                item_id = item.get("id")
                existing_ev = None
                if item.get("kind") not in CITATION_KINDS and isinstance(item_id, str) and _is_uuid(item_id.strip()):
                    existing_ev = conn.execute(
                        """
                        SELECT id, org_id, investigation_id, source, query_text,
                               range_start, range_end, result_hash, result, created_at
                        FROM evidence
                        WHERE org_id = %s AND investigation_id = %s AND id = %s
                        """,
                        (org_id, investigation_id, item_id.strip()),
                    ).fetchone()
                if existing_ev is not None:
                    ev_id = str(existing_ev["id"])
                    inserted_evidence.append(_norm_evidence_row(existing_ev))
                else:
                    ev_id = str(uuid.uuid4())
                    src, qtext, start, end, rhash, citation = citation_values(idx, item)
                    ev_row = conn.execute(
                        """
                        INSERT INTO evidence (
                            id, org_id, investigation_id, source, query_text,
                            range_start, range_end, result_hash, result, created_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id, org_id, investigation_id, source, query_text,
                                  range_start, range_end, result_hash, result, created_at
                        """,
                        (ev_id, org_id, investigation_id, src, qtext, start, end, rhash, Jsonb(citation), now),
                    ).fetchone()
                    conn.execute(
                        """
                        INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload, created_at)
                        VALUES (%s, %s, %s, 'evidence', %s, %s)
                        """,
                        (
                            org_id,
                            investigation_id,
                            step_run_id,
                            Jsonb({
                                "evidence_id": ev_id,
                                "source": src,
                                "query_text": qtext,
                                "result_hash": rhash,
                            }),
                            now,
                        ),
                    )
                    inserted_evidence.append(_norm_evidence_row(ev_row))
                ref_map[str(idx)] = ev_id
                if isinstance(item_id, str) and item_id.strip():
                    ref_map[item_id.strip()] = ev_id

            summary_ev_id = str(uuid.uuid4())
            summary_hash = _sha256_json(body_val)
            summary_row = conn.execute(
                """
                INSERT INTO evidence (
                    id, org_id, investigation_id, source, query_text,
                    range_start, range_end, result_hash, result, created_at
                )
                VALUES (%s, %s, %s, 'investigate', '', NULL, NULL, %s, %s, %s)
                RETURNING id, org_id, investigation_id, source, query_text,
                          range_start, range_end, result_hash, result, created_at
                """,
                (summary_ev_id, org_id, investigation_id, summary_hash, Jsonb(strip_raw(body_val)), now),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload, created_at)
                VALUES (%s, %s, %s, 'evidence', %s, %s)
                """,
                (
                    org_id,
                    investigation_id,
                    step_run_id,
                    Jsonb({
                        "evidence_id": summary_ev_id,
                        "source": "investigate",
                        "query_text": "",
                        "result_hash": summary_hash,
                    }),
                    now,
                ),
            )

            inserted_hypotheses = []
            inserted_links = []
            for h in validated_hypotheses:
                hyp_id = str(uuid.uuid4())
                h_row = conn.execute(
                    """
                    INSERT INTO hypotheses (
                        id, org_id, investigation_id, candidate_component,
                        statement, status, status_reason, created_at, updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, org_id, investigation_id, candidate_component,
                              statement, status, status_reason, created_at, updated_at
                    """,
                    (
                        hyp_id,
                        org_id,
                        investigation_id,
                        h["candidate_component"],
                        h["statement"],
                        h["status"],
                        h["status_reason"],
                        now,
                        now,
                    ),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO hypothesis_status_history (
                        org_id, hypothesis_id, from_status, to_status, reason, changed_at
                    )
                    VALUES (%s, %s, NULL, %s, %s, %s)
                    """,
                    (org_id, hyp_id, h["status"], h["status_reason"], now),
                )
                inserted_hypotheses.append(_norm_hypothesis(h_row))

                role = "eliminates" if h["status"] == "ruled_out" else "supports"
                for ref in h["evidence_refs"]:
                    resolved_id = ref_map.get(ref)
                    if resolved_id is None and _is_uuid(ref):
                        found = conn.execute(
                            """
                            SELECT id FROM evidence
                            WHERE org_id = %s AND investigation_id = %s AND id = %s
                            """,
                            (org_id, investigation_id, ref),
                        ).fetchone()
                        if found:
                            resolved_id = str(found["id"])
                    if resolved_id is None:
                        resolved_id = str(uuid.uuid4())
                        rhash = _sha256_json({"ref": ref})
                        conn.execute(
                            """
                            INSERT INTO evidence (
                                id, org_id, investigation_id, source, query_text,
                                range_start, range_end, result_hash, result, created_at
                            )
                            VALUES (%s, %s, %s, 'investigate_ref', %s, NULL, NULL, %s, %s, %s)
                            """,
                            (resolved_id, org_id, investigation_id, ref, rhash, Jsonb({"ref": ref}), now),
                        )
                        conn.execute(
                            """
                            INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload, created_at)
                            VALUES (%s, %s, %s, 'evidence', %s, %s)
                            """,
                            (
                                org_id,
                                investigation_id,
                                step_run_id,
                                Jsonb({
                                    "evidence_id": resolved_id,
                                    "source": "investigate_ref",
                                    "query_text": ref,
                                    "result_hash": rhash,
                                }),
                                now,
                            ),
                        )
                        ref_map[ref] = resolved_id
                    link_row = conn.execute(
                        """
                        INSERT INTO hypothesis_evidence (org_id, hypothesis_id, evidence_id, role, created_at)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (hypothesis_id, evidence_id, role) DO UPDATE SET role = EXCLUDED.role
                        RETURNING org_id, hypothesis_id, evidence_id, role, created_at
                        """,
                        (org_id, hyp_id, resolved_id, role, now),
                    ).fetchone()
                    inserted_links.append(_norm_hypothesis_evidence(link_row))

            return {
                "summary_evidence": _norm_evidence_row(summary_row),
                "evidence": inserted_evidence,
                "hypotheses": inserted_hypotheses,
                "hypothesis_evidence": inserted_links,
            }
