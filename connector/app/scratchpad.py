"""Incident scratchpad validation and persistence (M15-04, REQ-WF-055).

Writes happen only in the connector; the agent container never receives DB credentials.
Every conclusion, non-empty mitigation status, and remaining-risk item must carry at
least one citation id that resolves to an evidence ledger row with query, time range,
and result hash.
"""

from typing import Any

from .store import ledger as store_ledger
from .store import scratchpad as store_scratchpad
from .store.db import to_iso

WRITABLE_TURNS: frozenset[str] = frozenset({"investigate", "verify"})
MITIGATION_STATUSES: tuple[str, ...] = store_scratchpad.MITIGATION_STATUSES


class ScratchpadValidationError(ValueError):
    """Raised when an agent scratchpad fails citation or structure validation."""

    def __init__(self, reasons: list[str]) -> None:
        self.reasons = list(reasons)
        super().__init__("; ".join(self.reasons))


def _evidence_index(store, org_id: str, investigation_id: str | None) -> dict[str, dict]:
    if not investigation_id:
        return {}
    rows = store_ledger.list_evidence_by_investigation(store, org_id, investigation_id)
    return {str(r["id"]): r for r in rows}


def _resolve_citation(
    raw_id: str,
    evidence_by_id: dict[str, dict],
    ref_to_evidence_id: dict[str, str],
    reasons: list[str],
    context: str,
) -> str | None:
    cid = str(raw_id or "").strip()
    if not cid:
        reasons.append(f"{context}: empty citation id")
        return None
    resolved_id = ref_to_evidence_id.get(cid, cid)
    row = evidence_by_id.get(resolved_id)
    if row is None:
        reasons.append(f"{context}: unknown citation id {cid!r}")
        return None
    if not (row.get("query_text") or "").strip():
        reasons.append(f"{context}: evidence {resolved_id} missing query")
        return None
    if row.get("range_start") is None or row.get("range_end") is None:
        reasons.append(f"{context}: evidence {resolved_id} missing time range")
        return None
    if not (row.get("result_hash") or row.get("result_sha256") or "").strip():
        reasons.append(f"{context}: evidence {resolved_id} missing result hash")
        return None
    return resolved_id


def _format_citation(row: dict) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "query": row["query_text"],
        "range_start": to_iso(row["range_start"]) if row.get("range_start") is not None else None,
        "range_end": to_iso(row["range_end"]) if row.get("range_end") is not None else None,
        "result_hash": row.get("result_hash") or row.get("result_sha256") or "",
    }


def validate_scratchpad(
    scratchpad: dict[str, Any],
    *,
    store,
    org_id: str,
    investigation_id: str | None,
    ref_to_evidence_id: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Validate scratchpad fields and resolve every citation against the evidence ledger."""
    if not isinstance(scratchpad, dict):
        raise ScratchpadValidationError(["scratchpad must be an object"])

    ref_map = dict(ref_to_evidence_id or {})
    evidence_by_id = _evidence_index(store, org_id, investigation_id)
    reasons: list[str] = []

    impact = scratchpad.get("impact", "")
    if impact is None:
        impact = ""
    if not isinstance(impact, str):
        reasons.append("impact must be a string")
        impact = ""

    mitigation_status = scratchpad.get("mitigation_status", "none")
    if mitigation_status not in MITIGATION_STATUSES:
        reasons.append(f"invalid mitigation_status {mitigation_status!r}")

    raw_mitigation_cites = scratchpad.get("mitigation_citations") or []
    if not isinstance(raw_mitigation_cites, list):
        reasons.append("mitigation_citations must be a list")
        raw_mitigation_cites = []
    mitigation_citations: list[str] = []
    if mitigation_status != "none" and not raw_mitigation_cites:
        reasons.append(f"mitigation_status {mitigation_status!r} requires at least one citation")
    for raw_cid in raw_mitigation_cites:
        resolved = _resolve_citation(raw_cid, evidence_by_id, ref_map, reasons, "mitigation")
        if resolved and resolved not in mitigation_citations:
            mitigation_citations.append(resolved)

    def _validate_items(field_name: str) -> list[dict[str, Any]]:
        raw_items = scratchpad.get(field_name) or []
        if not isinstance(raw_items, list):
            reasons.append(f"{field_name} must be a list")
            return []
        normalized: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_items):
            if not isinstance(item, dict):
                reasons.append(f"{field_name}[{idx}] must be an object")
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                reasons.append(f"{field_name}[{idx}] missing text")
            cites = item.get("citation_ids")
            if not isinstance(cites, list) or not cites:
                reasons.append(f"{field_name}[{idx}] requires at least one citation")
                continue
            resolved_cites: list[str] = []
            for raw_cid in cites:
                resolved = _resolve_citation(
                    raw_cid, evidence_by_id, ref_map, reasons, f"{field_name}[{idx}]"
                )
                if resolved and resolved not in resolved_cites:
                    resolved_cites.append(resolved)
            normalized.append({"text": text, "citation_ids": resolved_cites})
        return normalized

    conclusions = _validate_items("conclusions")
    remaining_risk = _validate_items("remaining_risk")

    raw_evidence = scratchpad.get("evidence") or []
    if not isinstance(raw_evidence, list):
        reasons.append("evidence must be a list")
        raw_evidence = []
    evidence_ids: list[str] = []
    for raw_cid in raw_evidence:
        resolved = _resolve_citation(raw_cid, evidence_by_id, ref_map, reasons, "evidence")
        if resolved and resolved not in evidence_ids:
            evidence_ids.append(resolved)
    for extra in mitigation_citations:
        if extra not in evidence_ids:
            evidence_ids.append(extra)
    for group in (conclusions, remaining_risk):
        for item in group:
            for extra in item["citation_ids"]:
                if extra not in evidence_ids:
                    evidence_ids.append(extra)

    if reasons:
        raise ScratchpadValidationError(reasons)

    return {
        "impact": impact,
        "conclusions": conclusions,
        "mitigation_status": mitigation_status,
        "mitigation_citations": mitigation_citations,
        "remaining_risk": remaining_risk,
        "evidence": evidence_ids,
    }


def record_scratchpad(
    store,
    org_id: str,
    *,
    incident_id: str,
    channel_id: str,
    investigation_id: str | None,
    turn: str,
    scratchpad: dict[str, Any],
    ref_to_evidence_id: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Validate and upsert the incident_state row for investigate/verify turns only."""
    if turn not in WRITABLE_TURNS:
        return None
    validated = validate_scratchpad(
        scratchpad,
        store=store,
        org_id=org_id,
        investigation_id=investigation_id,
        ref_to_evidence_id=ref_to_evidence_id,
    )
    worker = store_scratchpad.ensure_worker(store, org_id, channel_id, role="incident")
    return store_scratchpad.upsert_incident_state(
        store,
        org_id,
        incident_id,
        worker_id=worker["id"],
        impact=validated["impact"],
        conclusions=validated["conclusions"],
        mitigation_status=validated["mitigation_status"],
        mitigation_citations=validated["mitigation_citations"],
        remaining_risk=validated["remaining_risk"],
        evidence=validated["evidence"],
    )


def read_scratchpad_with_citations(
    store,
    org_id: str,
    incident_id: str,
    *,
    investigation_id: str | None = None,
) -> dict[str, Any] | None:
    """Return the stored scratchpad with resolved evidence citation details."""
    row = store_scratchpad.get_incident_state(store, org_id, incident_id)
    if row is None:
        return None
    ev_rows = (
        store_ledger.list_evidence_by_investigation(store, org_id, investigation_id)
        if investigation_id
        else []
    )
    by_id = {str(r["id"]): r for r in ev_rows}
    citations = [_format_citation(by_id[cid]) for cid in row["evidence"] if cid in by_id]
    return {**row, "citations": citations}
