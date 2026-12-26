from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from connector.app.store import DEFAULT_ORG_ID, MemoryStore, investigations
from tools.mcp_app import create_asgi_app
from tools.overrides import overrides_for_store
from tools.registry import InMemoryToolRegistry, ToolPermission
from tools.server import ToolBlockedError, ToolServer
from tools.tokens import mint_turn_token


@pytest.fixture
def world():
    org = DEFAULT_ORG_ID
    actor_id = str(uuid4())
    other_org = str(uuid4())
    store = MemoryStore()
    investigations.create_investigation(store, org, slack_channel_id="C_TASK", owner_id=actor_id)
    registry = InMemoryToolRegistry()
    tool = registry.register({
        "org_id": org, "name": "inspect", "kind": "read", "connection_id": str(uuid4()),
    })
    other_tool = registry.register({
        "org_id": other_org, "name": "inspect", "kind": "read", "connection_id": str(uuid4()),
    })
    server = ToolServer(tool_registry=registry, evidence_store=store)
    actors = {
        "Bearer actor-member": (org, actor_id, "member"),
        "Bearer actor-admin": (org, actor_id, "admin"),
        "Bearer actor-viewer": (org, actor_id, "viewer"),
    }
    with TestClient(create_asgi_app(server, override_actor=actors.get)) as client:
        yield client, registry, tool, other_tool, store, server, actor_id


def _put(client, tool, permission, role="member", task="C_TASK"):
    return client.put(f"/tools/{tool.id}/overrides/task/{task}", json={
        "permission": permission,
        "set_by_role": "admin",
        "org_id": tool.org_id,
    }, headers={"Authorization": f"Bearer actor-{role}"})


def test_member_cannot_loosen_or_spoof_role(world):
    client, registry, tool, _, store, _, _ = world
    registry.set_permission(tool.id, "needs_approval")
    response = _put(client, tool, "always_allow")
    assert response.status_code == 403
    assert "needs_approval" in response.json()["detail"]
    assert overrides_for_store(store).get(tool, "C_TASK") is None


def test_member_can_tighten_and_read_gate_follows_channel_scope(world):
    client, _, tool, _, store, server, actor_id = world
    response = _put(client, tool, "needs_approval")
    assert response.status_code == 200
    assert response.json()["set_by_role"] == "member"
    assert response.json()["set_by"] == actor_id
    inv = investigations.find_investigation(store, tool.org_id, "C_TASK")
    token = mint_turn_token(tool.org_id, inv["id"])
    assert server.list_tools(token) == []
    with pytest.raises(ToolBlockedError, match="requires approval"):
        server.read(token=token, connection=tool.connection_id, tool=tool.name)
    other = investigations.create_investigation(store, tool.org_id, slack_channel_id="C_OTHER")
    assert [row["name"] for row in server.list_tools(mint_turn_token(tool.org_id, other["id"]))] == [tool.name]


@pytest.mark.parametrize("permission", list(ToolPermission))
def test_admin_can_set_any_value(world, permission):
    client, registry, tool, _, store, _, _ = world
    registry.set_permission(tool.id, "blocked")
    assert _put(client, tool, "blocked", "admin").status_code == 200
    assert _put(client, tool, permission.value, "admin").status_code == 200
    inv = investigations.find_investigation(store, tool.org_id, "C_TASK")
    assert overrides_for_store(store).get(tool, inv["id"]).permission is permission


def test_invalid_or_unauthorized_requests(world):
    client, _, tool, other_tool, store, _, _ = world
    assert _put(client, tool, "blocked", "unknown").status_code == 401
    assert _put(client, tool, "blocked", "viewer").status_code == 403
    assert _put(client, other_tool, "blocked", "admin").status_code == 404
    assert _put(client, tool, "invalid").status_code == 422
    assert _put(client, tool, "blocked", task="%20").status_code == 422
    assert _put(client, tool, "blocked", task=str(uuid4())).status_code == 404
    another = investigations.create_investigation(store, tool.org_id, owner_id=str(uuid4()))
    assert _put(client, tool, "blocked", task=another["id"]).status_code == 403
