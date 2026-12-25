"""Causal-chain and originating-failure consistency checks (M07-04).

Validates `symptoms`, `causal_chain`, `ruled_out` vs origin, and `fix.target`
against the service-card component list and stored evidence ledger. A failing
check downgrades `confidence` to `low` and records each reason in
`missing_or_contradictory` (consumed by M07-06).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Iterable

from .store import ledger as store_ledger
from .store.hypotheses import CANDIDATE_COMPONENTS

_NON_ITEM_EVIDENCE_SOURCES = frozenset({"investigate", "investigate_ref"})


@dataclass(frozen=True)
class CausalCheckResult:
    """Outcome of checking causal consistency on an investigate result."""

    ok: bool
    reasons: list[str] = field(default_factory=list)
    fix_target_mismatch: str | None = None
    chain_components: list[str] = field(default_factory=list)


def collect_evidence_refs(
    result: dict,
    *,
    store=None,
    org_id: str | None = None,
    investigation_id: str | None = None,
    extra_refs: Iterable[str] | None = None,
) -> set[str]:
    """Collect valid evidence reference ids from the result and/or stored ledger."""
    refs: set[str] = set()
    if isinstance(result, dict):
        for ev in result.get("evidence") or []:
            if isinstance(ev, dict):
                ev_id = ev.get("id")
                if isinstance(ev_id, str) and ev_id.strip():
                    refs.add(ev_id.strip())
    if store is not None and org_id and investigation_id:
        for row in store_ledger.list_evidence_by_investigation(store, org_id, investigation_id):
            if row.get("source") in _NON_ITEM_EVIDENCE_SOURCES:
                continue
            row_id = row.get("id")
            if isinstance(row_id, str) and row_id.strip():
                refs.add(row_id.strip())
            payload = row.get("result")
            if isinstance(payload, dict):
                item_id = payload.get("id")
                if isinstance(item_id, str) and item_id.strip():
                    refs.add(item_id.strip())
    if extra_refs is not None:
        for ref in extra_refs:
            if isinstance(ref, str) and ref.strip():
                refs.add(ref.strip())
    return refs


def chain_components_for(result: dict) -> list[str]:
    """Return ordered unique components on the causal chain, starting with origin."""
    ordered: list[str] = []
    seen: set[str] = set()

    def _add(comp) -> None:
        if isinstance(comp, str) and comp.strip():
            cleaned = comp.strip()
            if cleaned not in seen:
                seen.add(cleaned)
                ordered.append(cleaned)

    if not isinstance(result, dict):
        return ordered
    rc = result.get("root_cause")
    if isinstance(rc, dict):
        _add(rc.get("component"))
    chain = result.get("causal_chain")
    if isinstance(chain, list):
        for link in chain:
            if isinstance(link, dict):
                _add(link.get("from_component"))
                _add(link.get("to_component"))
    return ordered


def _ruled_out_components(result: dict) -> set[str]:
    out: set[str] = set()
    if not isinstance(result, dict):
        return out
    for item in result.get("ruled_out") or []:
        if isinstance(item, dict):
            comp = item.get("component")
            if isinstance(comp, str) and comp.strip():
                out.add(comp.strip())
    for hyp in result.get("hypotheses") or []:
        if isinstance(hyp, dict) and hyp.get("status") == "ruled_out":
            comp = hyp.get("component") or hyp.get("candidate_component")
            if isinstance(comp, str) and comp.strip():
                out.add(comp.strip())
    return out


def fix_target_mismatch_reason(result: dict) -> str | None:
    """Return a reason string when fix.target is not the origin or on the chain."""
    if not isinstance(result, dict):
        return None
    fix = result.get("fix")
    if not isinstance(fix, dict):
        return None
    action = str(fix.get("action") or "").strip()
    if not action or action == "none":
        return None
    chain_comps = chain_components_for(result)
    target = str(fix.get("target") or "").strip()
    if target and target in set(chain_comps):
        return None
    expected = ", ".join(chain_comps) if chain_comps else "?"
    return f"fix.target {target!r} is not on the causal chain ({expected})"


def check_causal_consistency(
    result: dict,
    *,
    known_evidence_refs: Iterable[str] | None = None,
    allowed_components: Iterable[str] | None = None,
    store=None,
    org_id: str | None = None,
    investigation_id: str | None = None,
) -> CausalCheckResult:
    """Verify causal chain, symptoms, ruled-out origin, and fix.target consistency."""
    allowed = set(allowed_components) if allowed_components is not None else set(CANDIDATE_COMPONENTS)
    if known_evidence_refs is not None:
        known_refs = {str(r).strip() for r in known_evidence_refs if isinstance(r, str) and r.strip()}
    else:
        known_refs = collect_evidence_refs(
            result,
            store=store,
            org_id=org_id,
            investigation_id=investigation_id,
        )

    reasons: list[str] = []
    if not isinstance(result, dict):
        return CausalCheckResult(ok=False, reasons=["investigate result must be an object"])

    rc = result.get("root_cause") if isinstance(result.get("root_cause"), dict) else {}
    origin = str(rc.get("component") or "").strip()
    trigger = str(rc.get("trigger_component") or "").strip()

    if origin not in allowed:
        reasons.append(f"root_cause.component {origin!r} is not in the service-card component list")
    if trigger not in allowed:
        reasons.append(f"root_cause.trigger_component {trigger!r} is not in the service-card component list")

    symptoms = result.get("symptoms")
    chain = result.get("causal_chain")
    differs = bool(origin and trigger and trigger != origin)

    if differs:
        if not isinstance(chain, list) or not chain:
            reasons.append(
                "causal_chain is required and must be non-empty when trigger_component differs from component"
            )
        if not isinstance(symptoms, list):
            reasons.append("symptoms is required when trigger_component differs from component")

    if chain is not None:
        if not isinstance(chain, list):
            reasons.append("causal_chain must be a list")
        elif chain:
            for idx, link in enumerate(chain):
                if not isinstance(link, dict):
                    reasons.append(f"causal_chain[{idx}] must be an object")
                    continue
                fc = str(link.get("from_component") or "").strip()
                tc = str(link.get("to_component") or "").strip()
                mech = str(link.get("mechanism") or "").strip()
                if fc not in allowed:
                    reasons.append(
                        f"causal_chain[{idx}].from_component {fc!r} is not in the service-card component list"
                    )
                if tc not in allowed:
                    reasons.append(
                        f"causal_chain[{idx}].to_component {tc!r} is not in the service-card component list"
                    )
                if not mech:
                    reasons.append(f"causal_chain[{idx}] is missing mechanism")
                raw_refs = link.get("evidence_refs")
                if not isinstance(raw_refs, list) or not raw_refs:
                    reasons.append(f"causal_chain[{idx}] ({fc} -> {tc}) has no evidence_refs")
                else:
                    cleaned_refs: list[str] = []
                    bad_ref = False
                    for r in raw_refs:
                        if not isinstance(r, str) or not r.strip():
                            bad_ref = True
                        else:
                            cleaned_refs.append(r.strip())
                    if bad_ref or not cleaned_refs:
                        reasons.append(f"causal_chain[{idx}] ({fc} -> {tc}) has empty or invalid evidence_refs")
                    else:
                        unresolved = [r for r in cleaned_refs if r not in known_refs]
                        if unresolved:
                            reasons.append(
                                f"causal_chain[{idx}] ({fc} -> {tc}) cites unresolved evidence_refs: "
                                + ", ".join(unresolved)
                            )

            first_from = str(chain[0].get("from_component") or "").strip() if isinstance(chain[0], dict) else ""
            if origin and first_from != origin:
                reasons.append(f"causal_chain starts at {first_from!r}, expected origin {origin!r}")

            last_to = str(chain[-1].get("to_component") or "").strip() if isinstance(chain[-1], dict) else ""
            if trigger and last_to != trigger:
                reasons.append(f"causal_chain ends at {last_to!r}, expected trigger {trigger!r}")

            for idx in range(len(chain) - 1):
                cur, nxt = chain[idx], chain[idx + 1]
                if not (isinstance(cur, dict) and isinstance(nxt, dict)):
                    continue
                cur_to = str(cur.get("to_component") or "").strip()
                nxt_from = str(nxt.get("from_component") or "").strip()
                if cur_to != nxt_from:
                    reasons.append(
                        f"causal_chain is disconnected between link {idx} ({cur_to!r}) and link {idx + 1} ({nxt_from!r})"
                    )

    ruled_out = _ruled_out_components(result)
    if origin and origin in ruled_out:
        reasons.append(f"origin component {origin!r} cannot also be ruled_out")

    if symptoms is not None:
        if not isinstance(symptoms, list):
            reasons.append("symptoms must be a list")
        else:
            for idx, sym in enumerate(symptoms):
                if not isinstance(sym, dict):
                    reasons.append(f"symptoms[{idx}] must be an object")
                    continue
                sc = str(sym.get("component") or "").strip()
                if sc not in allowed:
                    reasons.append(f"symptoms[{idx}].component {sc!r} is not in the service-card component list")
                if sc and sc in ruled_out and sc == origin:
                    msg = f"ruled_out component {sc!r} cannot appear in symptoms as origin"
                    if msg not in reasons:
                        reasons.append(msg)
                raw_refs = sym.get("evidence_refs")
                if isinstance(raw_refs, list) and raw_refs:
                    unresolved = [
                        r.strip()
                        for r in raw_refs
                        if isinstance(r, str) and r.strip() and r.strip() not in known_refs
                    ]
                    if unresolved:
                        reasons.append(
                            f"symptoms[{idx}] ({sc}) cites unresolved evidence_refs: " + ", ".join(unresolved)
                        )

    fix_mismatch = fix_target_mismatch_reason(result)
    if fix_mismatch:
        reasons.append(fix_mismatch)

    return CausalCheckResult(
        ok=not reasons,
        reasons=reasons,
        fix_target_mismatch=fix_mismatch,
        chain_components=chain_components_for(result),
    )


def apply_causal_consistency(
    result: dict,
    *,
    known_evidence_refs: Iterable[str] | None = None,
    allowed_components: Iterable[str] | None = None,
    store=None,
    org_id: str | None = None,
    investigation_id: str | None = None,
) -> tuple[dict, CausalCheckResult]:
    """Run causal consistency checks and apply low-confidence / missing_or_contradictory updates."""
    updated = copy.deepcopy(result) if isinstance(result, dict) else {}
    check = check_causal_consistency(
        updated,
        known_evidence_refs=known_evidence_refs,
        allowed_components=allowed_components,
        store=store,
        org_id=org_id,
        investigation_id=investigation_id,
    )
    if not check.ok:
        updated["confidence"] = "low"
        existing = [
            str(x).strip()
            for x in (updated.get("missing_or_contradictory") or [])
            if isinstance(x, str) and x.strip()
        ]
        for reason in check.reasons:
            if reason not in existing:
                existing.append(reason)
        updated["missing_or_contradictory"] = existing
    return updated, check
