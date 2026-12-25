"""connector/app/kb.py: front matter, runbook ids, "seen before" counting, runbook saves."""
from datetime import datetime, timezone

import pytest

from app import kb

NOW = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)


def write(base, rel, text):
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_front_matter_reads_keys_between_dashes():
    text = "---\nrunbook: stale-prices\nService: \"orders-sync\"\n---\nbody"
    assert kb.front_matter(text) == {"runbook": "stale-prices", "service": "orders-sync"}


@pytest.mark.parametrize("text", ["", "no front matter", "---\nrunbook: x\n(no closing line)"])
def test_front_matter_missing_or_unclosed_is_empty(text):
    assert kb.front_matter(text) == {}


@pytest.mark.parametrize("value, expected", [
    ("stale-prices", "stale-prices"),
    ("runbooks/Stale_Prices.md", "stale-prices"),
    ("`db-pool`", "db-pool"),
    ("", None),
    (None, None),
    ("!!!", None),
    ("a--b", "a-b"),  # cleaned, where a skill name is refused (app/skills.py)
    ("-A_b-", "a-b"),
    ("a" * 64, "a" * 48),
])
def test_clean_id(value, expected):
    assert kb.clean_id(value) == expected


def test_clean_id_is_capped():
    assert len(kb.clean_id("a" * 200)) <= kb.ID_MAX


def test_free_runbook_id_skips_taken_ids(tmp_path):
    assert kb.free_runbook_id("db-pool", str(tmp_path)) == "db-pool"
    write(tmp_path, "runbooks/db-pool.md", "x")
    write(tmp_path, "runbooks/db-pool-2.md", "x")
    assert kb.free_runbook_id("db-pool", str(tmp_path)) == "db-pool-3"


def test_resolve_runbook_from_path_note_and_bare_id(tmp_path):
    write(tmp_path, "runbooks/db-pool.md", "x")
    write(tmp_path, "incidents/2026-11-28-a.md", "---\nrunbook: db-pool\n---\n")
    assert kb.resolve_runbook("see runbooks/db-pool.md", str(tmp_path)) == "db-pool"
    assert kb.resolve_runbook("incidents/2026-11-28-a.md", str(tmp_path)) == "db-pool"
    assert kb.resolve_runbook("db-pool", str(tmp_path)) == "db-pool"
    assert kb.resolve_runbook("no-such-runbook", str(tmp_path)) is None


def test_seen_before_counts_notes_by_front_matter(tmp_path):
    write(tmp_path, "runbooks/db-pool.md", "x")
    write(tmp_path, "incidents/a.md", "---\nrunbook: db-pool\n---\n")
    write(tmp_path, "incidents/b.md", "---\nrunbook: db-pool\n---\n")
    write(tmp_path, "incidents/c.md", "---\nrunbook: other\n---\n")
    write(tmp_path, "incidents/notes.txt", "runbook: db-pool")  # not a .md note
    seen = kb.seen_before("runbooks/db-pool.md", str(tmp_path))
    assert seen == {"runbook_id": "db-pool", "source": "runbooks/db-pool.md", "count": 2, "exists": True}


def test_seen_before_unknown_source_is_none(tmp_path):
    assert kb.seen_before("none", str(tmp_path)) is None


def test_save_runbook_new_then_update_keeps_history(tmp_path):
    out = kb.save_runbook("db-pool", "# Db pool", "step 1", NOW, str(tmp_path), base=kb.NEW)
    assert out == {"path": "runbooks/db-pool.md", "history": None}
    first = (tmp_path / "runbooks/db-pool.md").read_text()
    assert first == "# Db pool\nstep 1\n"

    base = kb.runbook_sha("db-pool", str(tmp_path))
    out = kb.save_runbook("db-pool", "# Db pool", "step 2", NOW, str(tmp_path), base=base)
    assert out["history"].startswith("runbooks/history/db-pool-")
    assert (tmp_path / out["history"]).read_text() == first
    assert "step 2" in (tmp_path / "runbooks/db-pool.md").read_text()


def test_save_runbook_stale_draft_writes_nothing(tmp_path):
    kb.save_runbook("db-pool", "# Db pool", "v1", NOW, str(tmp_path), base=kb.NEW)
    with pytest.raises(kb.RunbookChanged):
        kb.save_runbook("db-pool", "# Db pool", "v2", NOW, str(tmp_path), base=kb.NEW)
    assert "v1" in (tmp_path / "runbooks/db-pool.md").read_text()


def test_save_runbook_rejects_unsafe_id(tmp_path):
    with pytest.raises(ValueError):
        kb.save_runbook("../etc/passwd", "h", "b", NOW, str(tmp_path))


def test_seed_copies_postmortem_skill_and_preserves_volume_edits(tmp_path):
    from conftest import ROOT

    seed_dir = ROOT / "kb"
    kb_dir = tmp_path / "cinipal-kb"
    kb_dir.mkdir()
    kb.seed(str(kb_dir), str(seed_dir))

    skill_path = kb_dir / "skills" / "postmortem" / "SKILL.md"
    tmpl_path = kb_dir / "skills" / "postmortem" / "template.md"
    assert skill_path.is_file()
    assert tmpl_path.is_file()

    custom_text = tmpl_path.read_text() + "\n## Team notes\nKeep me across restarts.\n"
    tmpl_path.write_text(custom_text)

    # Simulate connector restart re-running seed()
    kb.seed(str(kb_dir), str(seed_dir))
    assert tmpl_path.read_text() == custom_text


def test_metadata_falls_back_to_plain_files(tmp_path):
    write(tmp_path, "runbooks/plain.md", "# Plain\n")
    meta = kb.metadata("runbooks/plain.md", str(tmp_path))
    assert meta["path"] == "runbooks/plain.md"
    assert meta["content_type"] == "text/markdown"
    assert len(meta["sha256"]) == 64
    assert meta["etag"] == f'"{meta["sha256"]}"'
    assert meta["size_bytes"] == len("# Plain\n".encode())


def test_front_matter_alerts_parses_inline_list():
    text = "---\nalerts: [StalePrices, OrdersSyncErrors]\n---\nbody"
    assert kb.front_matter_alerts(text) == ["StalePrices", "OrdersSyncErrors"]
    assert kb.front_matter_alerts("# no front matter") == []


def test_alert_rule_from_standin_text():
    text = ":rotating_light: *Alert firing: StalePrices*\nLabels: service=orders-sync\n"
    assert kb.alert_rule_from_text(text) == "StalePrices"
    assert kb.alert_rule_from_text("no alert here") is None
