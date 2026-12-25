"""Tests for M13-05 repeat-work detection, link formatting, and 'Investigate anyway'."""

from __future__ import annotations

from pathlib import Path

from connector.app.messages import repeat_message
from connector.app.repeat import find_repeat_match, gate_or_investigate


def _seed_kb(tmp_path: Path, *, with_permalink: bool = False) -> Path:
    incidents = tmp_path / "incidents"
    incidents.mkdir(parents=True)
    extra = "permalink: https://slack.example/archives/C001/p1700000001\n" if with_permalink else ""
    (incidents / "2026-12-20-stale-prices.md").write_text(
        f"---\nalert: StalePrices\nrunbook: stale-prices\n{extra}---\n# Prior incident\n",
        encoding="utf-8",
    )
    return tmp_path


def test_repeat_match_with_permalink_skips_investigate_and_posts_link(tmp_path: Path):
    kb = _seed_kb(tmp_path, with_permalink=False)
    standin = [
        {
            "alert": "StalePrices",
            "runbook": "stale-prices",
            "channel": "C-OLD-1",
            "permalink": "https://slack.example/archives/C-OLD-1/p999",
        }
    ]
    agent_calls: list[str] = []
    posted: list[tuple[str, list]] = []

    res = gate_or_investigate(
        "StalePrices",
        "C-NEW-1",
        kb_dir=kb,
        standin_incidents=standin,
        run_investigate=lambda: agent_calls.append("investigate"),
        post_repeat=lambda m: posted.append(
            repeat_message(m.runbook_path, permalink=m.permalink, channel="C-NEW-1", alert_rule=m.alert_rule)
        ),
    )

    assert res["skipped"] is True
    assert agent_calls == []
    assert len(posted) == 1
    plain, blocks = posted[0]
    assert "Repeats earlier work:" in plain
    assert "https://slack.example/archives/C-OLD-1/p999" in plain
    assert "runbooks/stale-prices.md" in plain
    action_ids = [el["action_id"] for el in blocks[1]["elements"]]
    assert action_ids == ["investigate_anyway"]


def test_repeat_match_without_permalink_posts_runbook_only(tmp_path: Path):
    kb = _seed_kb(tmp_path, with_permalink=False)
    match = find_repeat_match("StalePrices", kb)
    assert match is not None
    assert match.permalink is None
    assert match.runbook_path == "runbooks/stale-prices.md"

    plain, blocks = repeat_message(match.runbook_path, permalink=match.permalink)
    assert plain == "Repeats earlier work: runbooks/stale-prices.md"
    assert blocks[1]["elements"][0]["text"]["text"] == "Investigate anyway"


def test_investigate_anyway_starts_normal_investigation(tmp_path: Path):
    kb = _seed_kb(tmp_path, with_permalink=True)
    agent_calls: list[str] = []
    posted: list[object] = []

    res = gate_or_investigate(
        "StalePrices",
        "C-NEW-2",
        kb_dir=kb,
        run_investigate=lambda: agent_calls.append("investigate") or "started",
        post_repeat=lambda m: posted.append(m),
        force=True,
    )

    assert res["skipped"] is False
    assert agent_calls == ["investigate"]
    assert posted == []
