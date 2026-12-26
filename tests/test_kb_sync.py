"""Unit tests for M09-03 Knowledge source sync engine (REQ-KNW-025..032)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from connector.app import kb
from connector.app.kb_sync import SourcePathError, SourceSyncEngine


def test_initial_recurring_and_manual_sync_plus_depth_4_and_non_md_skip(tmp_path: Path):
    src_dir = tmp_path / "src"
    kb_dir = tmp_path / "kb"
    deep = src_dir / "a" / "b" / "c" / "d"
    deep.mkdir(parents=True)
    (deep / "deep-runbook.md").write_text("# Deep runbook\n", encoding="utf-8")
    (src_dir / "notes.txt").write_text("not markdown\n", encoding="utf-8")
    (src_dir / "diagram.png").write_bytes(b"\x89PNG\r\n")

    t0 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
    engine = SourceSyncEngine(kb_dir)
    src, run1 = engine.create_source(
        org_id="org-1",
        kind="local_seed",
        root_path=str(src_dir),
        interval_s=600,
        now=t0,
    )
    assert run1.status == "ok"
    assert run1.added == 1
    assert run1.skipped_non_md == 2
    assert (kb_dir / "a" / "b" / "c" / "d" / "deep-runbook.md").is_file()
    assert not (kb_dir / "notes.txt").exists()

    # Not due yet at t0 + 300s
    assert engine.run_due_syncs(now=t0 + timedelta(seconds=300)) == []

    # Due at t0 + 600s
    (src_dir / "second.md").write_text("# Second\n", encoding="utf-8")
    due_runs = engine.run_due_syncs(now=t0 + timedelta(seconds=600))
    assert len(due_runs) == 1
    assert due_runs[0].added == 1

    # Manual sync immediately
    manual = engine.start_sync(src.id, now=t0 + timedelta(seconds=610))
    assert manual.status == "ok"
    assert manual.added == 0


def test_delete_and_move_remove_from_kb_volume_and_set_deleted_at(tmp_path: Path):
    src_dir = tmp_path / "src"
    kb_dir = tmp_path / "kb"
    src_dir.mkdir()
    (src_dir / "old.md").write_text("# Old\n", encoding="utf-8")

    engine = SourceSyncEngine(kb_dir)
    src, _ = engine.create_source(org_id="org-1", kind="local_seed", root_path=str(src_dir))
    assert (kb_dir / "old.md").is_file()

    # Move old.md -> moved.md
    (src_dir / "old.md").rename(src_dir / "moved.md")
    run2 = engine.start_sync(src.id)
    assert run2.status == "ok"
    assert run2.added == 1
    assert run2.removed == 1
    assert not (kb_dir / "old.md").exists()
    assert (kb_dir / "moved.md").is_file()
    assert engine.documents[(src.id, "old.md")].deleted_at is not None


def test_imported_document_refuses_in_app_edit_and_overwrites_on_next_sync(tmp_path: Path):
    src_dir = tmp_path / "src"
    kb_dir = tmp_path / "kb"
    (src_dir / "runbooks").mkdir(parents=True)
    (src_dir / "runbooks" / "cache-clear.md").write_text("# Original\n", encoding="utf-8")

    engine = SourceSyncEngine(kb_dir)
    src, _ = engine.create_source(org_id="org-1", kind="github", root_path=str(src_dir))

    # In-app editor refuses to save over imported path
    with pytest.raises(kb.ImportedDocumentError):
        kb.save_runbook(
            "cache-clear",
            "<!-- edited -->",
            "# Tampered",
            datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc),
            kb_dir=str(kb_dir),
        )

    # Even if modified directly on disk, next sync overwrites it
    (kb_dir / "runbooks" / "cache-clear.md").write_text("# Local tamper\n", encoding="utf-8")
    run2 = engine.start_sync(src.id)
    assert run2.updated == 1
    assert (kb_dir / "runbooks" / "cache-clear.md").read_text(encoding="utf-8") == "# Original\n"


def test_failed_sync_redacts_error_and_preserves_last_success_at(tmp_path: Path):
    src_dir = tmp_path / "src"
    kb_dir = tmp_path / "kb"
    src_dir.mkdir()
    (src_dir / "ok.md").write_text("# OK\n", encoding="utf-8")

    should_fail = False

    def lister(_src):
        if should_fail:
            raise RuntimeError("auth failed with xoxb-1234567890-secret-token")
        return {"ok.md": b"# OK\n"}

    t0 = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
    engine = SourceSyncEngine(kb_dir, file_lister=lister)
    src, run1 = engine.create_source(org_id="org-1", kind="github", root_path="docs/runbooks", now=t0)
    assert run1.status == "ok"
    good_ts = src.last_success_at
    assert good_ts == t0

    should_fail = True
    run2 = engine.start_sync(src.id, now=t0 + timedelta(minutes=15))
    assert run2.status == "failed"
    assert "xoxb-" not in (run2.error or "")
    status = engine.source_status(src.id)
    assert status["last_success_at"] == good_ts
    assert len(status["failed_runs"]) == 1


def test_dotdot_root_path_refused_and_symlink_outside_root_not_followed(tmp_path: Path):
    kb_dir = tmp_path / "kb"
    engine = SourceSyncEngine(kb_dir)

    with pytest.raises(SourcePathError):
        engine.create_source(org_id="org-1", kind="local_seed", root_path="/tmp/foo/../bar")

    # Symlink outside root is not followed
    outside = tmp_path / "outside.md"
    outside.write_text("# SECRET OUTSIDE\n", encoding="utf-8")
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "inside.md").write_text("# INSIDE\n", encoding="utf-8")
    (src_dir / "escape.md").symlink_to(outside)

    src, run = engine.create_source(org_id="org-1", kind="local_seed", root_path=str(src_dir))
    assert run.status == "ok"
    assert run.added == 1
    assert (kb_dir / "inside.md").is_file()
    assert not (kb_dir / "escape.md").exists()

    # Mutating root_path to contain '..' is also refused at sync time
    src.root_path = str(src_dir) + "/../src"
    bad_run = engine.start_sync(src.id)
    assert bad_run.status == "failed"
    assert ".." in (bad_run.error or "")
