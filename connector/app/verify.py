"""Check citations and gate findings against retained read-tool results."""

import hashlib
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .audit_redact import load_redaction_patterns, redact_text
from .store import StaleWorkerError
from .store import hypotheses, ledger

TURN = "verify-findings"
READ_TOOLS = {"log": "loki_query_range", "metric": "prom_query_range"}
NO_ROOT_CAUSE = "no verified root cause"
LOG_PREFIX = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z \S+ ")


def redact_result(value, *, key="", patterns=None):
    if patterns is None:
        patterns = load_redaction_patterns(required=True)
    if isinstance(value, str):
        return redact_text(value, patterns=patterns, skip_pii=key in {
            "ts", "evidence_id", "new_evidence_id", "hypothesis_id",
        })
    if isinstance(value, list):
        return [redact_result(item, key=key, patterns=patterns) for item in value]
    if isinstance(value, dict):
        return {name: redact_result(item, key=name, patterns=patterns) for name, item in value.items()}
    return value


def matches_citation(item: dict, row: dict) -> bool:
    text = row.get("result_redacted")
    if row.get("refused") or not isinstance(text, str) or not text:
        return False
    kind = item.get("kind")
    if kind == "log":
        excerpt = item.get("excerpt")
        if not isinstance(excerpt, str) or not excerpt.strip() or len(excerpt.splitlines()) != 1:
            return False
        for line in text.splitlines():
            prefix = LOG_PREFIX.match(line)
            if prefix and excerpt in line[prefix.end():]:
                return True
        return False
    if kind == "metric":
        try:
            ts = datetime.fromisoformat(item.get("ts") or "")
            value = Decimal(str(item.get("value")))
        except (ValueError, TypeError, InvalidOperation):
            return False
        for line in text.splitlines():
            if not line.startswith("  "):
                continue
            try:
                timestamp, sample = line.split()
                if datetime.fromisoformat(timestamp) == ts and Decimal(sample) == value:
                    return True
            except (ValueError, InvalidOperation):
                continue
    return False


def prepare(evidence: list[dict], rows: list[dict]) -> tuple[list[dict], list[dict | None]]:
    originals = []
    queries = {}
    for item in evidence:
        tool = READ_TOOLS.get(item.get("kind"))
        original = next((
            row for row in reversed(rows)
            if tool and row["tool"] == tool and row["query_text"] == item.get("query")
            and row["range_start"] and row["range_end"] and not row["result"].get("replay_of")
            and matches_citation(item, row)
        ), None)
        originals.append(original)
        if original:
            query = queries.setdefault(original["id"], {
                "evidence_id": original["id"],
                "connection": original["source"],
                "tool": original["tool"],
                "query": original["query_text"],
                "range_start": original["range_start"].isoformat(),
                "range_end": original["range_end"].isoformat(),
                "citations": [],
            })
            query["citations"].append(item)
    return list(queries.values()), originals


def gate(store, org_id: str, inv_id: str, body: dict, recorded: dict, rerun, *, test_runs=()) -> tuple[dict, dict]:
    initial_evidence = body.get("evidence") or []
    evidence = list(initial_evidence)
    test_positions = {}
    for run in test_runs:
        child_evidence = run.get("evidence") or []
        test_positions[run["hypothesis_id"]] = range(len(evidence), len(evidence) + len(child_evidence))
        evidence.extend(child_evidence)
    before = ledger.list_evidence_by_investigation(store, org_id, inv_id)
    queries, originals = prepare(evidence, before)
    reason = ""
    verdicts = {}
    if queries:
        try:
            response = rerun({"queries": queries})
            if response.get("ok") is not True:
                reason = redact_result(str(response.get("error") or "verifier turn failed"))[:300]
            else:
                reported = response["result"]["queries"]
                verdicts = {item["evidence_id"]: item for item in reported}
                if len(verdicts) != len(reported) or verdicts.keys() != {q["evidence_id"] for q in queries}:
                    raise ValueError("verifier did not return one verdict per query")
        except StaleWorkerError:
            raise
        except Exception as exc:
            reason = redact_result(str(exc))[:300] or "invalid verifier response"

    prior_ids = {row["id"] for row in before}
    fresh = {
        row["id"]: row for row in ledger.list_evidence_by_investigation(store, org_id, inv_id)
        if row["id"] not in prior_ids
    } if verdicts and not reason else {}
    checks = []
    for item, original in zip(evidence, originals):
        verdict = verdicts.get(original["id"], {}) if original else {}
        new_id = verdict.get("new_evidence_id")
        replay = fresh.get(new_id) if isinstance(new_id, str) else None
        trusted_replay = bool(
            original and replay and replay["result_sha256"]
            and replay["result"].get("replay_of") == original["id"]
            and replay["result_sha256"] == verdict.get("result_sha256")
        )
        reproduced = trusted_replay and verdict.get("reproduced") is True and matches_citation(item, replay)
        checks.append({
            "kind": item.get("kind"),
            "status": "verified" if original else "unverified",
            "evidence_id": original["id"] if original else None,
            "reproduced": reproduced,
            "new_evidence_id": replay["id"] if trusted_replay else None,
            "result_sha256": replay["result_sha256"] if trusted_replay else None,
        })

    initial_checks = checks[:len(initial_evidence)]
    refs = {str(i): check["reproduced"] for i, check in enumerate(initial_checks)}
    refs.update({
        item["id"]: check["reproduced"]
        for item, check in zip(initial_evidence, initial_checks) if item.get("id")
    })
    chain_verified = all(
        refs.get(ref) is True
        for part in ("causal_chain", "symptoms")
        for entry in body.get(part) or []
        for ref in entry.get("evidence_refs") or []
    )
    kept = []
    winner_verified = False
    for original, row in zip(body.get("hypotheses") or [], recorded["hypotheses"]):
        positions = test_positions.get(row["id"])
        if positions is not None:
            if not positions or not all(checks[i]["reproduced"] for i in positions):
                hypotheses.update_hypothesis_status(store, org_id, row["id"], status="open", reason="not verified")
            continue
        cited = original.get("evidence_refs") or []
        is_winner = row["status"] in hypotheses.ROOT_CAUSE_STATUSES
        verified = bool(cited) and all(refs.get(ref) is True for ref in cited)
        if is_winner:
            verified &= chain_verified
        if verified:
            kept.append(original)
            winner_verified |= is_winner
        elif row["status"] != "open" or row["status_reason"] != "not verified":
            hypotheses.update_hypothesis_status(store, org_id, row["id"], status="open", reason="not verified")

    # Legacy results have no hypothesis references; every cited item supports the single root cause.
    if not body.get("hypotheses"):
        winner_verified = chain_verified and bool(initial_checks) and all(check["reproduced"] for check in initial_checks)

    metadata = {"verified": winner_verified, "reason": reason, "evidence": checks}
    ledger.append_ledger_entry(store, org_id, inv_id, "evidence", {"turn": TURN, "verification": metadata})
    ruled_out = body.get("ruled_out") or [
        {"component": h.get("component"), "why": h.get("reason"), "evidence_refs": h.get("evidence_refs")}
        for h in body.get("hypotheses") or [] if h["status"] == "ruled_out"
    ]
    ruled_out = [
        {**entry, "evidence_refs": [ref for ref in entry.get("evidence_refs") or [] if refs.get(ref)]}
        for entry in ruled_out
    ]
    if not winner_verified:
        return {
            "root_cause": {"summary": NO_ROOT_CAUSE},
            "confidence": "low",
            "ruled_out": ruled_out,
            "missing_or_contradictory": body.get("missing_or_contradictory") or [],
            "verification": {"verified": False, "reason": reason or "not verified"},
        }, metadata
    return {
        **body, "hypotheses": kept, "ruled_out": ruled_out,
        "evidence": [item for item, check in zip(initial_evidence, initial_checks) if check["reproduced"]],
        "verification": {"verified": True},
    }, metadata


def seed_replay_evidence(store, org_id: str, inv_id: str, *, turn_id: str | None = None) -> None:
    """Supply synthetic read-tool output for the locked investigation replay."""
    path = Path(__file__).with_name("verify_replay.json")
    existing = ledger.list_evidence_by_investigation(store, org_id, inv_id)
    for fixture in json.loads(path.read_text(encoding="utf-8")):
        if any(row["query_text"] == fixture["query"] and row["tool"] == fixture["tool"] for row in existing):
            continue
        _replay_evidence(store, org_id, inv_id, {
            "source": fixture["connection"], "tool": fixture["tool"], "query_text": fixture["query"],
            "range_start": datetime.fromisoformat("2026-11-29T13:45:00Z"),
            "range_end": datetime.fromisoformat("2026-11-29T14:15:00Z"),
            "result_redacted": fixture["text"],
        }, turn_id=turn_id)


def _replay_evidence(store, org_id: str, inv_id: str, row: dict, *, original_id=None, turn_id=None) -> dict:
    # The fixture is already redacted, just like tool-server output.
    text = row["result_redacted"]
    body = text.encode()
    return ledger.add_evidence(
        store, org_id, inv_id, source=row["source"], tool=row["tool"], query_text=row["query_text"],
        range_start=row["range_start"], range_end=row["range_end"], result_redacted=text,
        turn_id=turn_id, result_bytes=len(body), result_sha256=hashlib.sha256(body).hexdigest(),
        result={"replay_of": original_id} if original_id else {},
    )


def replay_turn(store, org_id: str, inv_id: str, obj: dict) -> dict:
    rows = {row["id"]: row for row in ledger.list_evidence_by_investigation(store, org_id, inv_id)}
    results = []
    for query in obj["queries"]:
        original = rows[query["evidence_id"]]
        new = _replay_evidence(store, org_id, inv_id, original, original_id=original["id"])
        results.append({
            "evidence_id": original["id"], "new_evidence_id": new["id"],
            "result_sha256": new["result_sha256"],
            "reproduced": all(matches_citation(item, new) for item in query["citations"]),
        })
    return {"ok": True, "result": {"queries": results}}
