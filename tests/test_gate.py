"""Unit tests for M02-06: the execution gate between an approval and the write it covers."""

import uuid

import pytest
from app import flow as flow_mod
from app.actor import ActorResult
from app.policy import PolicyDecision, check
from app.store import DEFAULT_ORG_ID as ORG
from app.store import investigations, proposals
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.demo import demo_writes_enabled, ensure_demo_connections
from connectors.store import InMemoryConnectionStore
from secrets_store import SecretStore
from secrets_store.store import secret_repo_for_store
from tools.executor import ActionExecutor
from tools.policy_resolve import TaskOverride
from tools.registry import DEMO_CONNECTION_IDS, InMemoryToolRegistry, ToolPermission, seed_builtin_tools
from tools.server import ConnectorReadOutput, ToolServer, register_builtin_read_tools
from tools.tokens import mint_turn_token

from test_policy_enforcement import _admin_actor, _make_world

pytestmark = pytest.mark.usefixtures("approvers")

CONNECTION = DEMO_CONNECTION_IDS["orders-sync"]


def _connections(*, write_enabled: bool = True) -> InMemoryConnectionStore:
    store = InMemoryConnectionStore()
    for name, connection_id in DEMO_CONNECTION_IDS.items():
        store.create_connection(
            ORG, name, "orders-sync", (), {"base_url": "http://orders-sync:8080"},
            write_enabled=write_enabled, connection_id=connection_id,
        )
        store.add_destination(
            ORG, connection_id, host="orders-sync", port=8080, scheme="http", approved_by=ORG,
        )
    return store


def _set_write_enabled(connections: InMemoryConnectionStore, enabled: bool) -> None:
    row = connections.get_connection(CONNECTION, org_id=ORG)
    connections.update_connection(
        CONNECTION, ORG, name=row.name, plugin=row.plugin, environments=row.environments,
        config=row.config, status=row.status, write_enabled=enabled,
    )


def _propose(*, connections=None, actor_client=None, with_credential=True):
    connections = connections or _connections()
    flow, slack, store, _registry, pol_store, tx = _make_world(
        connection_store=connections, actor_client=actor_client,
    )
    flow.secret_store = SecretStore(EnvelopeCrypto(LocalFileKekProvider.from_bytes(b"\x18" * 32)), store)
    if with_credential:
        flow.secret_store.put(ORG, CONNECTION, "write", "gate-test-credential")
    inv_id = investigations.create_investigation(store, ORG, slack_channel_id="C_GATE")["id"]
    res = flow._run_propose_fix_step(
        "C_GATE",
        inv_id,
        {
            "fix": {"action": "restart_worker_pool", "target": "orders-sync", "params": {"pool": "orders-writer-12"},
                    "reason": "pool exhausted"},
            "root_cause": {"summary": "pool exhausted"},
        },
        "1700.1",
        {"ok": True},
        {},
    )
    deferred: list[tuple] = []
    flow.tasks.approved = lambda task: False
    flow._enqueue = lambda cid, fn, *args: deferred.append((fn, args))
    return flow, store, pol_store, tx, connections, res, deferred


def _click(flow, proposal_id: str, user: str = "U_MEMBER") -> None:
    flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": user}}, approve=True)


def _approve(flow, store, proposal_id: str) -> None:
    _click(flow, proposal_id)
    assert proposals.get_proposal(store, ORG, proposal_id)["state"] == "running"


def _execute(flow, store, proposal_id: str) -> dict:
    row = proposals.get_proposal(store, ORG, proposal_id)
    return flow._send_fix("C_GATE", flow._proposal_entry(row), proposal_id, row["decided_by"])


def _events(flow, kind: str) -> list[dict]:
    return [ev["data"] for ev in flow.events.get("C_GATE") if ev["type"] == kind]


def test_all_three_stages_go_through_m03_with_the_current_connection(monkeypatch):
    calls: list[tuple[str, dict]] = []
    real = flow_mod.policy_check

    def spy(stage, *args, **kwargs):
        calls.append((stage, kwargs))
        return real(stage, *args, **kwargs)

    monkeypatch.setattr(flow_mod, "policy_check", spy)
    flow, store, _pol, tx, connections, res, _ = _propose()
    _approve(flow, store, res["proposal_id"])
    _execute(flow, store, res["proposal_id"])

    assert [stage for stage, _ in calls] == ["request", "approve", "run"]
    for _stage, kwargs in calls:
        assert kwargs["connection_store"] is connections
        assert kwargs["connection"]["write_enabled"] is True
    assert calls[0][1]["approval_record"] is None
    for _stage, kwargs in calls[1:]:
        assert kwargs["approval_record"]["args_hash"]
    assert len(tx.requests) == 1


def test_blocked_after_proposal_is_refused_at_approval():
    flow, store, pol_store, tx, _conns, res, _ = _propose()
    pol_store.set_policy(ORG, "restart_worker_pool", "blocked", set_by="admin")
    _click(flow, res["proposal_id"])

    assert proposals.get_proposal(store, ORG, res["proposal_id"])["state"] == "needs_approval"
    assert _events(flow, "approval_refused")[0]["reason"] == "tool_blocked"
    assert tx.requests == []


def test_task_override_blocks_execution_and_records_permission_sources():
    flow, store, _pol, tx, _conns, res, _ = _propose()
    _approve(flow, store, res["proposal_id"])
    tool = flow.tool_registry.find_by_name(ORG, CONNECTION, "restart_worker_pool")
    flow.tool_overrides.put(tool, "C_GATE", TaskOverride(ToolPermission.BLOCKED, str(uuid.uuid4()), "member"))

    assert _execute(flow, store, res["proposal_id"])["reason"] == "tool_blocked"
    assert tx.requests == []
    events = _events(flow, "permission_checked")
    assert [(event["stage"], event["source"]) for event in events] == [
        ("request", "org_policy"), ("approve", "org_policy"), ("run", "task_override"),
    ]
    assert events[-1]["task_id"] == "C_GATE"


def test_blocked_after_approval_is_refused_at_execute():
    flow, store, pol_store, tx, _conns, res, _ = _propose()
    _approve(flow, store, res["proposal_id"])
    pol_store.set_policy(ORG, "restart_worker_pool", "blocked", set_by="admin")

    assert _execute(flow, store, res["proposal_id"])["reason"] == "tool_blocked"
    assert tx.requests == []


def _write_disabled(connections, _store):
    _set_write_enabled(connections, False)


def _unhealthy(connections, _store):
    connections.record_health(ORG, CONNECTION, ok=False, detail_redacted="down", latency_ms=1, status="unhealthy")


def _connection_revoked(connections, _store):
    connections.mark_credentials_revoked(ORG, CONNECTION)


def _secret_revoked(_connections, store):
    repo = secret_repo_for_store(store)
    repo.insert_active(secret_id=str(uuid.uuid4()), org_id=ORG, connection_id=CONNECTION, purpose="write",
                       ciphertext=b"synthetic", key_id="k1")
    repo.revoke_all(CONNECTION, org_id=ORG)


def _missing(connections, _store):
    connections.get_connection = lambda *args, **kwargs: None


STATES = [
    (_write_disabled, "connection_write_disabled"),
    (_unhealthy, "connection_unhealthy"),
    (_connection_revoked, "connection_credentials_revoked"),
    (_secret_revoked, "connection_credentials_revoked"),
    (_missing, "connection_not_found"),
]


@pytest.mark.parametrize(("change", "reason"), STATES)
def test_connection_state_refuses_the_write_at_approval(change, reason):
    flow, store, _pol, tx, connections, res, deferred = _propose()
    change(connections, store)
    _click(flow, res["proposal_id"])

    assert proposals.get_proposal(store, ORG, res["proposal_id"])["state"] == "needs_approval"
    assert _events(flow, "approval_refused")[0]["reason"] == reason
    assert deferred == []
    assert tx.requests == []


@pytest.mark.parametrize(("change", "reason"), STATES)
def test_connection_state_changed_after_approval_refuses_the_write_at_execute(change, reason):
    flow, store, _pol, tx, connections, res, _ = _propose()
    _approve(flow, store, res["proposal_id"])
    change(connections, store)

    assert _execute(flow, store, res["proposal_id"])["reason"] == reason
    assert proposals.get_proposal(store, ORG, res["proposal_id"])["state"] == "blocked"
    assert tx.requests == []


def test_action_naming_a_secret_needs_an_active_write_credential(monkeypatch):
    monkeypatch.setattr(ActionExecutor, "secret_names", lambda self, *args: ["TOKEN"])
    _flow, _store, _pol, _tx, _conns, res, _ = _propose(with_credential=False)
    assert res["blocked"] is True


def test_read_only_connection_gets_no_proposal():
    flow, store, _pol, tx, _conns, res, _ = _propose(connections=_connections(write_enabled=False))
    assert res["blocked"] is True
    assert proposals.list_proposals(store, ORG) == []
    assert _events(flow, "policy_blocked")[0]["reason"] == "connection_write_disabled"
    assert tx.requests == []


@pytest.mark.parametrize("tampered", [{"pool": "orders-writer-99"}, None])
def test_arguments_that_do_not_match_the_approved_hash_are_refused(tampered):
    flow, store, _pol, tx, _conns, res, _ = _propose()
    _approve(flow, store, res["proposal_id"])
    row = store.db.proposals[res["proposal_id"]]
    if tampered is None:
        row["args_hash"] = None
    else:
        row["args"]["params"] = tampered

    assert _execute(flow, store, res["proposal_id"])["reason"] == "args_hash_mismatch"
    assert tx.requests == []


def test_check_refuses_a_mismatched_approval_record():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    args = {"action": "restart_worker_pool", "target": "orders-sync", "params": {"pool": "a"}}
    record = {"args_hash": proposals.args_hash("restart_worker_pool", "orders-sync", {"pool": "a"})}
    common = dict(actor=_admin_actor(), registry=registry, approved=True, approval_record=record)

    assert check("run", "restart_worker_pool", ORG, action_args=args, **common).decision is PolicyDecision.ALLOW
    for changed in ({**args, "params": {"pool": "b"}}, {**args, "target": "payment-webhook"}, None):
        res = check("run", "restart_worker_pool", ORG, action_args=changed, **common)
        assert res.reason == "args_hash_mismatch"


class _RoleClient:
    def __init__(self):
        self.role = "admin"

    def resolve(self, user_id, **_kwargs):
        return ActorResult(mapped=True, is_bot=False, user_id=user_id, org_id=ORG, role=self.role,
                           can_approve=self.role in ("admin", "member"), principal_kind="person")


def test_approver_role_is_read_again_before_the_run():
    roles = _RoleClient()
    flow, store, _pol, tx, _conns, res, _ = _propose(actor_client=roles)
    _approve(flow, store, res["proposal_id"])
    roles.role = "viewer"

    assert _execute(flow, store, res["proposal_id"])["blocked"] is True
    assert tx.requests == []


def test_read_tool_runs_on_a_read_only_connection():
    registry = InMemoryToolRegistry()
    register_builtin_read_tools(registry, ORG)
    connections = InMemoryConnectionStore()
    tool = next(row for row in registry.list_tools(ORG) if row.name == "loki_query_range")
    connections.create_connection(ORG, "loki", "loki", (), {"base_url": "http://lgtm:3100"},
                                  write_enabled=False, connection_id=tool.connection_id)
    connections.add_destination(ORG, tool.connection_id, host="lgtm", port=3100, scheme="http", approved_by="admin")
    connections.record_health(ORG, tool.connection_id, ok=True, detail_redacted="ready", latency_ms=1, status="healthy")
    _flow, _slack, store, *_ = _make_world()
    inv_id = str(uuid.uuid4())
    server = ToolServer(
        tool_registry=registry,
        evidence_store=store,
        connection_store=connections,
        token_secret="unit-test-tool-token-secret",
        connectors={"loki_query_range": lambda ctx: ConnectorReadOutput(text="line", row_count=1)},
    )
    token = mint_turn_token(ORG, inv_id, secret="unit-test-tool-token-secret")

    out = server.read(token=token, connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'})

    assert out.row_count == 1
    assert check("run", tool, ORG, registry=registry, connection_store=connections).allowed


@pytest.mark.parametrize(
    ("env", "expected"),
    [({}, False), ({"E2E_TEST_HOOKS": "0", "CINIPAL_DEMO_PROFILE": "0"}, False),
     ({"E2E_TEST_HOOKS": "1"}, True), ({"CINIPAL_DEMO_PROFILE": "1"}, True)],
)
def test_demo_writes_need_the_demo_profile_or_test_hooks(env, expected):
    assert demo_writes_enabled(env) is expected


def test_demo_seed_grants_write_only_in_demo_mode_including_existing_rows(monkeypatch):
    monkeypatch.delenv("E2E_TEST_HOOKS", raising=False)
    monkeypatch.delenv("CINIPAL_DEMO_PROFILE", raising=False)
    connections = InMemoryConnectionStore()
    assert not any(row.write_enabled for row in ensure_demo_connections(connections, ORG))

    monkeypatch.setenv("CINIPAL_DEMO_PROFILE", "1")
    assert all(row.write_enabled for row in ensure_demo_connections(connections, ORG))
    assert all(connections.get_connection(i, org_id=ORG).write_enabled for i in DEMO_CONNECTION_IDS.values())
