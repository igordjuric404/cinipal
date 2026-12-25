"""Tests for M13-05 post-incident self-assessment, /assessments endpoint, and tuning queue."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from connector.app.agent import docker_command
from connector.app.assessments import append_assessment, list_assessments
from connector.app.messages import review_message
from evals.tuning_queue import (
    enqueue_assessments,
    enqueue_runbook_diffs,
    load_assessments_file,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_review_schema_prompt_and_replay_fixture_valid():
    schema_path = REPO_ROOT / "agent" / "schema-review.json"
    prompt_path = REPO_ROOT / "agent" / "prompt-review.md"
    fixture_path = REPO_ROOT / "evals" / "fixtures" / "replay-review.jsonl"

    assert schema_path.is_file()
    assert prompt_path.is_file()
    assert fixture_path.is_file()

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    lines = [json.loads(line) for line in fixture_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    result_line = [ln for ln in lines if ln.get("type") == "result"][-1]
    output = result_line["structured_output"]

    required = set(schema["required"])
    assert required == set(output.keys())
    assert output["root_cause_right"] in set(schema["properties"]["root_cause_right"]["enum"])
    assert isinstance(output["root_cause_reason"], str) and output["root_cause_reason"]
    assert isinstance(output["missing_data"], list)
    assert isinstance(output["faster_path"], list)
    assert 0.0 <= float(output["confidence"]) <= 1.0


def test_review_turn_docker_command_mounts_kb_read_only():
    cmd = docker_command(
        "C-INC-99",
        "review",
        "cinipal-agent-C-INC-99-review-1",
    )
    assert "review" in cmd
    assert any(":/kb:ro" in arg for arg in cmd)
    assert not any(":/kb:rw" in arg for arg in cmd)


def test_assessments_jsonl_persistence_and_since_filter(tmp_path: Path):
    jsonl = tmp_path / "assessments.jsonl"
    append_assessment(
        "C-INC-1",
        {
            "root_cause_right": "yes",
            "root_cause_reason": "Verified fix cleared alert.",
            "missing_data": [],
            "faster_path": ["Check runbooks first"],
            "confidence": 0.9,
        },
        session_id="sess-1",
        path=jsonl,
        now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
    )
    append_assessment(
        "C-INC-2",
        {
            "root_cause_right": "no",
            "root_cause_reason": "Missed downstream pool exhaustion.",
            "missing_data": ["pgbouncer pool wait metric"],
            "faster_path": ["Inspect DB pool metrics first"],
            "confidence": 0.45,
        },
        session_id="sess-2",
        path=jsonl,
        now=datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc),
    )

    all_rows = list_assessments(path=jsonl)
    assert len(all_rows) == 2

    recent = list_assessments(since="2026-12-24T00:00:00Z", path=jsonl)
    assert len(recent) == 1
    assert recent[0]["channel"] == "C-INC-2"
    assert recent[0]["root_cause_right"] == "no"

    # HTTP GET /assessments?since=<iso> contract
    api = FastAPI()

    @api.get("/assessments")
    def _get(since: str | None = None):
        return list_assessments(since=since, path=jsonl)

    client = TestClient(api)
    resp = client.get("/assessments", params={"since": "2026-12-24T00:00:00Z"})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["root_cause_right"] == "no"


def test_review_message_formats_short_slack_block():
    text, blocks = review_message(
        {
            "root_cause_right": "no",
            "root_cause_reason": "Missed cache stampede.",
            "missing_data": ["redis hit-rate"],
            "faster_path": ["Check redis metrics"],
            "confidence": 0.62,
        }
    )
    assert "root_cause_right=no" in text
    assert blocks[0]["block_id"] == "cinipal_self_assessment"
    md = blocks[0]["text"]["text"]
    assert "Missed cache stampede." in md
    assert "redis hit-rate" in md
    assert "Check redis metrics" in md


def test_tuning_queue_writes_draft_yaml_without_touching_kb_or_prompts(tmp_path: Path):
    jsonl = tmp_path / "assessments.jsonl"
    append_assessment(
        "C-INC-7",
        {
            "root_cause_right": "no",
            "root_cause_reason": "Root cause was wrong.",
            "missing_data": ["worker memory RSS"],
            "faster_path": ["Read OOMKilled events"],
            "confidence": 0.5,
        },
        path=jsonl,
        now=datetime(2026, 12, 25, 14, 0, tzinfo=timezone.utc),
    )

    kb_dir = tmp_path / "kb"
    (kb_dir / "runbooks" / "history").mkdir(parents=True)
    rb_current = kb_dir / "runbooks" / "stale-prices.md"
    rb_old = kb_dir / "runbooks" / "history" / "stale-prices-20261224.md"
    rb_old.write_text("# Stale Prices\nCheck cache.\n", encoding="utf-8")
    rb_current.write_text("# Stale Prices\nCheck cache and upstream feed.\n", encoding="utf-8")
    before_rb = rb_current.read_text(encoding="utf-8")

    queue_dir = tmp_path / "queue"
    a_files = enqueue_assessments(load_assessments_file(jsonl), queue_dir)
    d_files = enqueue_runbook_diffs(kb_dir, queue_dir)

    assert len(a_files) == 1
    assert len(d_files) == 1

    a_doc = yaml.safe_load(a_files[0].read_text(encoding="utf-8"))
    assert a_doc["status"] == "draft"
    assert a_doc["kind"] == "candidate_case"
    assert a_doc["requires_human_approval"] is True

    d_doc = yaml.safe_load(d_files[0].read_text(encoding="utf-8"))
    assert d_doc["status"] == "draft"
    assert d_doc["kind"] == "runbook_correction"
    assert "+Check cache and upstream feed." in d_doc["diff"]

    # KB and prompts must remain completely untouched
    assert rb_current.read_text(encoding="utf-8") == before_rb
