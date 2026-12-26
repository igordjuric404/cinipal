"""Unit tests for M11-04 one-hour session timeout sweeper."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.sessions import SessionRepository  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"


def test_session_timeout_sweeper_marks_old_sessions_failed_and_leaves_fresh_alone():
    t0 = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
    repo = SessionRepository(session_timeout_s=3600)

    _, old_sess = repo.create_or_continue(
        ORG_ID,
        created_by_key_id="key-1",
        input_text="stuck investigation",
        idempotency_key="t-old",
        now=t0,
    )
    _, fresh_sess = repo.create_or_continue(
        ORG_ID,
        created_by_key_id="key-1",
        input_text="recent investigation",
        idempotency_key="t-fresh",
        now=t0 + timedelta(minutes=30),
    )

    # At t0 + 61 minutes: old_sess (>3600s) fails with one event; fresh_sess (31m) stays running.
    timed_out = repo.sweep_timeouts(ORG_ID, now=t0 + timedelta(minutes=61))
    assert timed_out == [old_sess["id"]]
    assert repo.get_session(ORG_ID, old_sess["id"])["status"] == "failed"
    assert repo.get_session(ORG_ID, fresh_sess["id"])["status"] == "running"
    assert len(repo.events) == 1
    assert repo.events[0]["kind"] == "session_timed_out"
    assert repo.events[0]["session_id"] == old_sess["id"]
