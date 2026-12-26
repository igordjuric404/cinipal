"""Unit tests for M07-07 report revisions, milestone derivation, wait exclusion, and lineage."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app import milestones
from app.store import DEFAULT_ORG_ID, MemoryStore, events, investigations, revisions
from app.store.migrate import list_migration_files
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore

ROOT = Path(__file__).resolve().parents[1]
ORG = DEFAULT_ORG_ID
START = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


def _inv(store, **kwargs):
    return investigations.create_investigation(
        store, ORG, started_at=START, slack_channel_id=kwargs.pop("slack_channel_id", "C-MS"), **kwargs
    )


def _rev(store, inv_id, content, reason, at):
    return revisions.insert_revision(
        store, ORG, inv_id, content=content, reason=reason, created_at=at
    )


def _event(store, inv_id, type_, at, data=None):
    return events.append_event(
        store, ORG, incident_id="C-MS", type_=type_, data=data or {},
        investigation_id=inv_id, ts=at,
    )


def test_migration_0707_defines_revision_and_milestone_tables():
    versions = {ver: path for ver, _name, path in list_migration_files()}
    assert "0707" in versions
    sql = versions["0707"].read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS report_revisions" in sql
    assert "CREATE TABLE IF NOT EXISTS milestones" in sql
    assert "parent_id uuid REFERENCES investigations(id)" in sql
    assert "reinvestigation_of uuid REFERENCES investigations(id)" in sql
    assert "('initial', 'hypothesis_update', 'verified', 'revised')" in sql
    assert "('first_hypothesis', 'converged_root_cause', 'investigation_end')" in sql


def test_revision_repository_appends_and_never_updates():
    store = MemoryStore()
    inv = _inv(store)
    first = revisions.insert_revision(
        store, ORG, inv["id"],
        content={"hypotheses": [{"statement": "cache empty"}], "root_cause": {"summary": "A", "component": "price-cache"}},
        reason="initial",
        created_at=START + timedelta(seconds=10),
    )
    second = revisions.insert_revision(
        store, ORG, inv["id"],
        content={"hypotheses": [{"statement": "cache empty"}], "root_cause": {"summary": "B", "component": "price-cache"}},
        reason="verified",
        created_at=START + timedelta(seconds=20),
    )
    assert first["version"] == 1
    assert second["version"] == 2
    assert first["created_at"] == START + timedelta(seconds=10)
    assert second["id"] != first["id"]
    rows = revisions.list_revisions(store, ORG, inv["id"])
    assert [row["version"] for row in rows] == [1, 2]
    assert rows[0]["content"]["root_cause"]["summary"] == "A"
    assert rows[0]["reason"] == "initial"
    # The repository has no update path; rewriting history is a new version.
    assert not hasattr(revisions, "update_revision")
    listed = revisions.list_revisions(store, ORG, inv["id"])
    listed[1]["content"]["root_cause"]["summary"] = "changed"
    again = revisions.list_revisions(store, ORG, inv["id"])
    assert again[1]["content"]["root_cause"]["summary"] == "B"
    assert again[0]["version"] == 1
    assert again[0]["content"]["root_cause"]["summary"] == "A"


def test_milestone_derivation_one_change_several_changes_and_no_changes():
    store = MemoryStore()

    one = _inv(store, slack_channel_id="C-ONE")
    _rev(
        store, one["id"],
        {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        "initial", START + timedelta(seconds=12),
    )
    payload = milestones.refresh_milestones(store, ORG, one["id"])
    assert payload["measured"] is True
    assert payload["first_hypothesis"]["elapsed_seconds"] == 12
    assert payload["converged_root_cause"]["elapsed_seconds"] == 12
    assert payload["investigation_end"]["elapsed_seconds"] == 12

    several = _inv(store, slack_channel_id="C-SEV")
    _rev(
        store, several["id"],
        {"hypotheses": [{"statement": "import"}], "root_cause": {"summary": "import late", "component": "price-import"}},
        "initial", START + timedelta(seconds=8),
    )
    _rev(
        store, several["id"],
        {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        "hypothesis_update", START + timedelta(seconds=18),
    )
    _rev(
        store, several["id"],
        {
            "hypotheses": [{"statement": "cache"}],
            "root_cause": {"summary": "cache empty", "component": "price-cache"},
            "finished": True,
        },
        "revised", START + timedelta(seconds=40),
    )
    payload = milestones.refresh_milestones(store, ORG, several["id"])
    assert payload["first_hypothesis"]["at"].startswith("2026-12-26T12:00:08")
    # Root cause settled on the second revision and stayed there.
    assert payload["converged_root_cause"]["at"].startswith("2026-12-26T12:00:18")
    assert payload["investigation_end"]["at"].startswith("2026-12-26T12:00:40")

    unchanged = _inv(store, slack_channel_id="C-UNCH")
    body = {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}}
    _rev(store, unchanged["id"], body, "initial", START + timedelta(seconds=5))
    _rev(store, unchanged["id"], {**body, "finished": True}, "revised", START + timedelta(seconds=25))
    payload = milestones.refresh_milestones(store, ORG, unchanged["id"])
    assert payload["converged_root_cause"]["at"].startswith("2026-12-26T12:00:05")
    assert payload["investigation_end"]["at"].startswith("2026-12-26T12:00:25")


def test_wait_exclusion_subtracts_known_sixty_second_gap():
    store = MemoryStore()
    inv = _inv(store, slack_channel_id="C-WAIT")
    _rev(
        store, inv["id"],
        {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        "initial", START + timedelta(seconds=10),
    )
    _event(store, inv["id"], "fix_proposed", START + timedelta(seconds=20))
    _event(store, inv["id"], "fix_approved", START + timedelta(seconds=80))
    _rev(
        store, inv["id"],
        {
            "hypotheses": [{"statement": "cache"}],
            "root_cause": {"summary": "cache empty", "component": "price-cache"},
            "finished": True,
        },
        "revised", START + timedelta(seconds=100),
    )
    payload = milestones.refresh_milestones(store, ORG, inv["id"])
    # 100s wall time minus the 60s human wait.
    assert payload["investigation_end"]["elapsed_seconds"] == 40
    stored = {row["kind"]: row for row in revisions.list_milestones(store, ORG, inv["id"])}
    assert stored["investigation_end"]["excluded_wait_seconds"] == 60
    # The first hypothesis landed before the wait, so its elapsed time is unchanged.
    assert payload["first_hypothesis"]["elapsed_seconds"] == 10


def test_confirm_wait_from_m07_06_is_also_excluded():
    store = MemoryStore()
    inv = _inv(store, slack_channel_id="C-CONF")
    _rev(
        store, inv["id"],
        {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        "initial", START + timedelta(seconds=5),
    )
    _event(
        store, inv["id"], "root_cause_posted", START + timedelta(seconds=10),
        data={"analysis": {"confidence": "low"}},
    )
    _event(store, inv["id"], "root_cause_confirmed", START + timedelta(seconds=40))
    _rev(
        store, inv["id"],
        {
            "hypotheses": [{"statement": "cache"}],
            "root_cause": {"summary": "cache empty", "component": "price-cache"},
            "finished": True,
        },
        "revised", START + timedelta(seconds=50),
    )
    payload = milestones.refresh_milestones(store, ORG, inv["id"])
    assert payload["investigation_end"]["elapsed_seconds"] == 20


def test_measured_flag_false_without_revisions_still_returns_investigation_end():
    store = MemoryStore()
    inv = _inv(store, slack_channel_id="C-OLD")
    _event(store, inv["id"], "root_cause_posted", START + timedelta(seconds=15), data={"analysis": {"root_cause": {"summary": "guess"}}})
    _event(store, inv["id"], "agent_finished", START + timedelta(seconds=33), data={"ok": True})
    payload = milestones.get_milestones(store, ORG, inv["id"])
    assert payload["measured"] is False
    assert "converged_root_cause" not in payload
    assert payload["investigation_end"]["elapsed_seconds"] == 33
    assert payload["investigation_end"]["measured"] is False
    assert payload["first_hypothesis"] is None


def test_revisions_override_event_based_guess():
    store = MemoryStore()
    inv = _inv(store, slack_channel_id="C-OVR")
    # Event log would suggest the root cause at t=10 with summary "guess".
    _event(
        store, inv["id"], "root_cause_posted", START + timedelta(seconds=10),
        data={"analysis": {"root_cause": {"summary": "guess", "component": "orders-api"}}},
    )
    _event(store, inv["id"], "agent_finished", START + timedelta(seconds=90), data={"ok": True})
    _rev(
        store, inv["id"],
        {"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        "initial", START + timedelta(seconds=12),
    )
    _rev(
        store, inv["id"],
        {
            "hypotheses": [{"statement": "cache"}],
            "root_cause": {"summary": "cache empty", "component": "price-cache"},
            "finished": True,
        },
        "revised", START + timedelta(seconds=44),
    )
    payload = milestones.get_milestones(store, ORG, inv["id"])
    assert payload["measured"] is True
    assert payload["converged_root_cause"]["at"].startswith("2026-12-26T12:00:12")
    # End comes from the finish revision (44s), not from agent_finished (90s).
    assert payload["investigation_end"]["elapsed_seconds"] == 44
    assert payload["investigation_end"]["at"].startswith("2026-12-26T12:00:44")


def test_rerun_sets_parent_id_and_reinvestigation_of():
    store = MemoryStore()
    parent = _inv(store, slack_channel_id="C-PAR")
    child = investigations.create_investigation(
        store, ORG,
        slack_channel_id="C-PAR",
        parent_investigation_id=parent["id"],
        parent_id=parent["id"],
        reinvestigation_of=parent["id"],
        started_at=START + timedelta(minutes=5),
    )
    loaded = investigations.get_investigation(store, ORG, child["id"])
    assert loaded["parent_id"] == parent["id"]
    assert loaded["reinvestigation_of"] == parent["id"]
    follow = investigations.create_investigation(
        store, ORG, slack_channel_id="C-PAR", thread_ts="1.2",
        parent_investigation_id=parent["id"],
    )
    assert follow["parent_investigation_id"] == parent["id"]
    assert follow["parent_id"] is None
    assert follow["reinvestigation_of"] is None


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


def _api_world(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    store.set_org_sign_in(ORG, local_sign_in_enabled=True, oidc_enabled=True)
    settings = Settings(
        public_url="http://localhost:3100",
        oidc_issuer="http://localhost:3101",
        oidc_client_id="cinipal-test",
        dev_insecure_cookies=True,
        web_dist=tmp_path,
    )
    app = create_app(settings, store, ORG, clock=Clock())
    assert check_route_permissions(app) == []
    admin = store.create_local_user(ORG, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    member = store.create_local_user(ORG, "member@example.test", hash_password("member-pass-1234"), role="member")
    token = app.state.sessions.start(admin, auth_method="local")
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    client.cookies.set("cinipal_session", token)
    client.cookies.set("cinipal_csrf", "csrf-tok")
    return client, store, member, app, settings


def test_milestones_api_returns_derived_values(tmp_path):
    client, auth, member, app, settings = _api_world(tmp_path)
    db = auth.db
    inv = investigations.create_investigation(db, ORG, owner_id=member.id, started_at=START)
    revisions.insert_revision(
        db, ORG, inv["id"],
        content={"hypotheses": [{"statement": "cache"}], "root_cause": {"summary": "cache empty", "component": "price-cache"}},
        reason="initial",
        created_at=START + timedelta(seconds=9),
    )
    revisions.insert_revision(
        db, ORG, inv["id"],
        content={
            "hypotheses": [{"statement": "cache"}],
            "root_cause": {"summary": "cache empty", "component": "price-cache"},
            "finished": True,
        },
        reason="revised",
        created_at=START + timedelta(seconds=21),
    )
    resp = client.get(f"/api/v1/investigations/{inv['id']}/milestones")
    assert resp.status_code == 200
    body = resp.json()
    assert body["measured"] is True
    assert body["first_hypothesis"]["elapsed_seconds"] == 9
    assert body["converged_root_cause"]["elapsed_seconds"] == 9
    assert body["investigation_end"]["elapsed_seconds"] == 21
    missing = client.get(f"/api/v1/investigations/{uuid4()}/milestones")
    assert missing.status_code == 404

    old = investigations.create_investigation(db, ORG, owner_id=member.id, started_at=START, slack_channel_id="C-API")
    events.append_event(
        db, ORG, incident_id="C-API", type_="agent_finished", data={"ok": True},
        investigation_id=old["id"], ts=START + timedelta(seconds=18),
    )
    old_resp = client.get(f"/api/v1/investigations/{old['id']}/milestones")
    assert old_resp.status_code == 200
    old_body = old_resp.json()
    assert old_body["measured"] is False
    assert "converged_root_cause" not in old_body
    assert old_body["investigation_end"]["elapsed_seconds"] == 18
