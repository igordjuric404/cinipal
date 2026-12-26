"""M03-10: admin permission controls."""

import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import agent, tool_permissions
from app.policy import seed_default_policies
from app.store import DEFAULT_ORG_ID as ORG
from app.store import MemoryStore
from control.app import create_app
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from tools.overrides import InMemoryToolOverrides, TaskOverride
from tools.registry import AGENT_READ_TOOLS, InMemoryToolRegistry, ToolPermission, seed_builtin_tools
from app.policy import InMemoryPolicyStore, policy_store_for_store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def world():
    registry, policies = InMemoryToolRegistry(), InMemoryPolicyStore()
    seed_builtin_tools(registry, ORG)
    seed_default_policies(policies, ORG, registry=registry)
    return registry, policies, InMemoryToolOverrides(), MemoryStore()


def tool_named(registry, name):
    return next(t for t in registry.list_tools(ORG) if t.name == name)


def change(world, name, value, role="admin", **kwargs):
    registry = world[0]
    return tool_permissions.set_tool_permission(
        *world, ORG, tool_named(registry, name).id, value, actor_id="u1", role=role, **kwargs
    )


def review(world, name, role="admin"):
    return tool_permissions.review_tool(*world, ORG, tool_named(world[0], name).id, actor_id="u1", role=role)


def test_always_allow_needs_review_then_name_and_reason(world):
    assert tool_named(world[0], "restart_consumer").permission is ToolPermission.NEEDS_APPROVAL
    confirmed = {"confirm_name": "restart_consumer", "reason": "idempotent"}
    with pytest.raises(tool_permissions.ToolChangeRefused, match="review"):
        change(world, "restart_consumer", "always_allow", **confirmed)
    assert review(world, "restart_consumer")["reviewed_by"] == "u1"
    for missing in ({}, {"confirm_name": "restart_consumer"}, {"confirm_name": "other", "reason": "x"}):
        with pytest.raises(tool_permissions.ToolChangeRefused):
            change(world, "restart_consumer", "always_allow", **missing)
    view = change(world, "restart_consumer", "always_allow", **confirmed)
    assert (view["permission"], view["set_by"], view["reason"]) == ("always_allow", "u1", "idempotent")
    assert view["set_at"] and view["reviewed_at"] and view["default_permission"] == "needs_approval"
    assert world[0].get(view["id"], org_id=ORG).permission is ToolPermission.ALWAYS_ALLOW


@pytest.mark.parametrize("role", ["member", None])
def test_non_admin_cannot_change_or_review(world, role):
    for call in (lambda: change(world, "restart_consumer", "blocked", role=role),
                 lambda: review(world, "restart_consumer", role=role)):
        with pytest.raises(tool_permissions.ToolChangeRefused) as refused:
            call()
        assert refused.value.kind == "forbidden"


def test_views_show_task_overrides_and_reasons(world):
    registry, policies, overrides, _ = world
    overrides.put(tool_named(registry, "disable_flag"), "C1", TaskOverride(ToolPermission.BLOCKED, "u2", "admin"))
    views = {v["name"]: v for v in tool_permissions.list_tool_views(registry, policies, overrides, ORG, role="member")}
    assert views["disable_flag"]["task_overrides"] == [{"task_id": "C1", "permission": "blocked"}]
    assert {o["disabled_reason"] for o in views["disable_flag"]["options"]} == {"Needs an admin role"}


def test_changes_are_audited(world):
    registry, _, overrides, store = world
    policies = policy_store_for_store(store)
    seed_default_policies(policies, ORG, registry=registry)
    world = registry, policies, overrides, store
    change(world, "disable_flag", "blocked")
    change(world, "disable_flag", "blocked")
    review(world, "restart_consumer")
    rows = [r for r in world[3].db.audit_events.values() if r["activity_type"] == "tool_permissions_updated"]
    assert len(rows) == 2
    assert rows[0]["payload"] == {
        "type": "tool_permissions_updated", "scope": "organization", "tool": "disable_flag",
        "from": "needs_approval", "to": "blocked",
        "changes": [{"field": "permission", "from": "needs_approval", "to": "blocked"}],
    }


def test_blocked_reads_follow_the_registry(world):
    registry, policies = world[0], world[1]
    assert tool_permissions.blocked_read_tools(registry, policies, ORG) == []
    change(world, "cinipal-logs", "blocked")
    change(world, "kb-read", "blocked")
    assert tool_permissions.blocked_read_tools(registry, policies, ORG) == ["cinipal-logs", "kb-read"]
    with pytest.raises(tool_permissions.ToolChangeRefused):
        change(world, "cinipal-metrics", "needs_approval")


def allowlist(tmp_path, blocked):
    """The --allowedTools the entry script passes to a fake `claude`."""
    script = (ROOT / "agent" / "bin" / "cinipal-agent").read_text()
    app_dir, fake_bin = tmp_path / "app", tmp_path / "bin"
    app_dir.mkdir(exist_ok=True)
    fake_bin.mkdir(exist_ok=True)
    (app_dir / "prompt-investigate.md").write_text("p")
    (app_dir / "schema-investigate.json").write_text("{}")
    entry = tmp_path / "cinipal-agent"
    entry.write_text(
        script.replace("APP=/opt/cinipal", f"APP={app_dir}")
        .replace("cd /kb", f"cd {tmp_path}")
        .replace("/state/claude", f"{tmp_path}/state/claude"),
    )
    fake = fake_bin / "claude"
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {tmp_path}/args\n')
    fake.chmod(0o755)
    env = {
        **os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}", "HOME": str(tmp_path),
        "AGENT_BACKEND": "claude", "AGENT_MODE": "real", "CLAUDE_CODE_OAUTH_TOKEN": "x",
        "CINIPAL_BLOCKED_READS": blocked,
    }
    subprocess.run(["bash", str(entry), "investigate"], input="{}", text=True, env=env, capture_output=True,
                   timeout=60, check=False)
    args = (tmp_path / "args").read_text().splitlines()
    if "--allowedTools" not in args:
        return []
    rest = args[args.index("--allowedTools") + 1:]
    end = next((i for i, a in enumerate(rest) if a.startswith("--")), len(rest))
    return rest[:end]


def test_agent_allowlist_omits_blocked_reads(tmp_path):
    rules = [t.allow_rule for t in AGENT_READ_TOOLS]
    assert allowlist(tmp_path, "") == rules
    assert allowlist(tmp_path, "cinipal-logs,kb-read") == rules[1:3]
    assert allowlist(tmp_path, ",".join(t.name for t in AGENT_READ_TOOLS)) == []


@pytest.mark.parametrize("name", ["cinipal-logs", "cinipal-metrics", "cinipal-knowledge"])
def test_blocked_helper_refuses(name):
    result = subprocess.run(["bash", str(ROOT / "agent" / "bin" / name)], capture_output=True, text=True,
                            env={**os.environ, "CINIPAL_BLOCKED_READS": name}, timeout=30, check=False)
    assert result.returncode == 2
    assert "blocked by an admin" in result.stderr


def test_turn_container_gets_the_block_list():
    plain = agent.docker_command("C1", "investigate", "n")
    assert "CINIPAL_BLOCKED_READS" not in plain
    blocked = agent.docker_command("C1", "investigate", "n", blocked_reads=["kb-read"])
    assert "CINIPAL_BLOCKED_READS" in blocked and "KNOWLEDGE_SEARCH_TOKEN" in blocked
    assert not any(part.endswith(":/kb:ro") for part in blocked)


def test_turn_fails_closed_when_permissions_cannot_be_read(monkeypatch):
    def broken(incident_id, investigation_id):
        raise RuntimeError("database down")

    monkeypatch.setattr(agent, "_blocked_reads_provider", broken)
    result = agent.run_turn("C1", "investigate", {}, lambda *a: None, "n", 5)
    assert result["ok"] is False and "tool permissions" in result["error"]


def test_api_reads_for_members_and_writes_for_admins(world, tmp_path):
    registry, policies, _, store = world
    users = MemoryAuthStore()
    users.set_org_sign_in(ORG, local_sign_in_enabled=True)
    for role in ("admin", "member"):
        users.create_local_user(ORG, f"{role}@example.test", hash_password("password-1234"), role=role)
    app = create_app(Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path),
                     users, ORG, tool_registry=registry, policy_store=policies, audit_store=store)

    def sign_in(role):
        client = TestClient(app, base_url="http://localhost:3100")
        client.get("/auth/providers")
        headers = {"X-CSRF-Token": client.cookies.get("cinipal_csrf", ""), "Origin": "http://localhost:3100"}
        done = client.post("/auth/local/login", headers=headers,
                           json={"email": f"{role}@example.test", "password": "password-1234"})
        assert done.status_code == 200, done.text
        headers["X-CSRF-Token"] = client.cookies.get("cinipal_csrf", "")
        return client, headers

    tool_id = tool_named(registry, "disable_flag").id
    for role, status in (("member", 403), ("admin", 200)):
        client, headers = sign_in(role)
        assert client.get("/api/v1/tools").status_code == 200
        response = client.put(f"/api/v1/tools/{tool_id}/permission", headers=headers, json={"permission": "blocked"})
        assert response.status_code == status, response.text
    assert client.put("/api/v1/tools/nope/permission", headers=headers,
                      json={"permission": "blocked"}).status_code == 404
