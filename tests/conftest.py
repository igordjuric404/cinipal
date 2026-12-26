"""Unit tests: fast, no Docker daemon, no Slack, no model calls. Run with `make test`.

The connector is imported as the package `app` (connector/app/), the demo service
as flat modules (demo/app/faults.py is `faults`), the same way their images run them.
"""
import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))
sys.path.insert(0, str(ROOT / "demo" / "app"))


@pytest.fixture
def approvers(monkeypatch):
    """Give the fake Slack users who click Approve in the tests the approval right (M02-09)."""
    monkeypatch.setenv("CINIPAL_ADMIN_SLACK_IDS", "U1,U_MEMBER,U_APPROVER,U_ADMIN,U_ADMIN2,U-ALICE")


def enable_fix_writes(store, org_id=None, *actions):
    from app.store import DEFAULT_ORG_ID, write_access

    org_id = org_id or DEFAULT_ORG_ID
    write_access.set_write_access(store, org_id, True, actor_id="test-admin")
    for action in actions or ("rebuild_price_cache",):
        write_access.set_action_allowed(store, org_id, action, True, actor_id="test-admin")


def enable_alert_writes(store, org_id, reference):
    from uuid import uuid4

    from app.store import alerts, write_access

    connection_id = str(uuid4())
    if store.is_memory:
        alerts.put_memory_alert(store, {
            "id": reference, "org_id": org_id, "connection_id": connection_id,
            "source_id": "test", "fingerprint": reference, "action": "fire", "alert_time": None,
        })
    else:
        with store.connection() as conn:
            conn.execute(
                "INSERT INTO alert_connections (id, org_id, name, token_hash) VALUES (%s, %s, %s, 'test')",
                (connection_id, org_id, connection_id),
            )
            conn.execute(
                """INSERT INTO alerts (org_id, connection_id, source_id, fingerprint, action, alert_time)
                   VALUES (%s, %s, 'test', %s, 'fire', now())""",
                (org_id, connection_id, reference),
            )
    write_access.set_alert_write_enabled(store, org_id, connection_id, True, actor_id="test-admin")


def load_oracle():
    """The e2e test oracle e2e/lib/scenarios.py (expected answers for the 7 incident kinds).
    Loaded by file path so the rest of e2e/lib is not imported."""
    path = ROOT / "e2e" / "lib" / "scenarios.py"
    spec = importlib.util.spec_from_file_location("scenarios_oracle", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scenarios_oracle"] = mod
    spec.loader.exec_module(mod)
    return mod
