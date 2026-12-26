"""Current-input binding and deterministic intake and result replays."""

import hashlib
import json
from datetime import datetime
from pathlib import Path

from jsonschema import validate

from app import depth
from control.ingest.alerts import render_alert_payload
from control.ingest.filters import evaluate_alert_filters
from control.ingest.store import MemoryAlertStore

from evals.lib.cases import load_cases
from evals.score import deterministic_check

INPUTS = (
    "agent/bin/*", "agent/prompt-*.md", "agent/schema-*.json", "agent/fixtures/*.jsonl",
    "agent/Dockerfile", "agent/cursor-cli-config.json", "kb/**/*.md", "evals/*.yaml", "evals/cases/*.json",
    "evals/fixtures/*", "evals/prompts/*", "evals/schema/*", "evals/replay-manifest.json",
    "evals/gate.py", "evals/score.py", "evals/lib/*.py", "requirements-runtime.lock", "connector/requirements.txt",
    "connector/app/**/*.py", "control/ingest/**/*.py",
    "common/**/*.py", "connectors/**/*.py", "tools/**/*.py",
)


def input_digest(root: Path) -> str:
    digest = hashlib.sha256()
    files = {path for pattern in INPUTS for path in root.glob(pattern) if path.is_file()}
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def case_manifest(root):
    cases = {case["id"]: case for case in load_cases(root / "evals/cases", approved_only=False)}
    manifest = json.loads((root / "evals/replay-manifest.json").read_text(encoding="utf-8"))
    if not cases or set(cases) != set(manifest):
        raise ValueError(f"Replay manifest does not match the case files: {sorted(set(cases) ^ set(manifest))}.")
    for case_id, entry in manifest.items():
        if bool(entry.get("fixture")) == bool(entry.get("model_exclusion")):
            raise ValueError(f"{case_id}: declare a model replay fixture or an exclusion.")
    return cases, manifest


def replay_cases(root: Path) -> int:
    cases, manifest = case_manifest(root)
    alerts = MemoryAlertStore()
    connection = alerts.create_connection("synthetic-org", name="Eval intake", token_hash="unused",
                                          min_severity="critical")
    for case_id, case in cases.items():
        alarm = case["alert"]
        payload = {"id": case_id, "action": "fire", "time": alarm["fired_at"], "labels": {
            **alarm["labels"], "alertname": alarm["rule_name"], "severity": "info",
        }}
        [low] = render_alert_payload(payload, None)
        if evaluate_alert_filters([], connection, labels=low.labels).auto_investigate:
            raise ValueError(f"{case_id}: an informational event crossed the critical threshold.")
        payload["labels"]["severity"] = "critical"
        [high] = render_alert_payload(payload, None)
        route = evaluate_alert_filters([], connection, labels=high.labels)
        if high.labels.get("alertname") != alarm["rule_name"] or high.labels.get("service") != alarm["labels"].get("service"):
            raise ValueError(f"{case_id}: intake lost the case identity.")
        if not route.auto_investigate or depth.dispatch_for_mode(route.mode)["turn"] != "triage":
            raise ValueError(f"{case_id}: a critical event did not enter adaptive triage.")
        start, end = [datetime.fromisoformat(case["window"][key]) for key in ("start", "end")]
        if not start <= high.alert_time <= end:
            raise ValueError(f"{case_id}: incorrect normalized alert time.")
        entry = manifest[case_id]
        if entry.get("record") and not (root / entry["record"]).is_file():
            raise ValueError(f"{case_id}: referenced knowledge record is missing.")
        if fixture := entry.get("fixture"):
            rows = [json.loads(line) for line in (root / fixture).read_text(encoding="utf-8").splitlines()]
            [result] = [row["structured_output"] for row in rows if row["type"] == "result" and not row["is_error"]]
            if result.get("fix") is not None:
                result["fix"].setdefault("params", {})
            schema = json.loads((root / "agent/schema-investigate-replay-v1.json").read_text(encoding="utf-8"))
            validate(result, schema)
            passed, reasons = deterministic_check(result, case)
            if not passed:
                raise ValueError(f"{case_id}: {', '.join(reasons)}.")
    return len(cases)
