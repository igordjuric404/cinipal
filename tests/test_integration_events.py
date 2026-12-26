"""M03-13: connection create, update and delete write integration lifecycle audit events."""

from fastapi.testclient import TestClient

from app.store import MemoryStore
from app.store import audit as store_audit
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from test_connections import ORG, make_service, save_kwargs


def _lifecycle(store, activity_type: str) -> list[dict]:
    return store_audit.list_audit_events(store, ORG, activity_type=activity_type)


def _assert_fields(row: dict, *, connection_id: str, name: str, plugin: str, created_by: str | None):
    payload = row["payload"]
    assert payload["integration_id"] == connection_id
    assert payload["name"] == name
    assert payload["type"] == plugin
    assert payload["plugin"] == plugin
    assert payload["created_by"] == created_by
    assert row["integration_key"] == connection_id


def test_create_update_delete_write_one_integration_event_each():
    service, connections, _secrets, _plugin = make_service()
    audit_store = MemoryStore()
    service.audit_store = audit_store
    actor = "user-admin-1"

    created = service.save(ORG, **save_kwargs(), actor_id=actor)
    assert created.ok
    connection_id = created.connection.id
    created_events = _lifecycle(audit_store, "integration.created")
    assert len(created_events) == 1
    _assert_fields(
        created_events[0], connection_id=connection_id, name="fake-prod", plugin="fake", created_by=actor,
    )

    updated = service.save(
        ORG,
        **{**save_kwargs(), "name": "fake-prod-renamed", "connection_id": connection_id},
        actor_id=actor,
    )
    assert updated.ok
    updated_events = _lifecycle(audit_store, "integration.updated")
    assert len(updated_events) == 1
    _assert_fields(
        updated_events[0],
        connection_id=connection_id,
        name="fake-prod-renamed",
        plugin="fake",
        created_by=actor,
    )

    deleted = service.delete(ORG, connection_id, actor_id=actor)
    assert deleted.id == connection_id
    assert connections.get_connection(connection_id, org_id=ORG) is None
    deleted_events = _lifecycle(audit_store, "integration.deleted")
    assert len(deleted_events) == 1
    _assert_fields(
        deleted_events[0],
        connection_id=connection_id,
        name="fake-prod-renamed",
        plugin="fake",
        created_by=actor,
    )


def _signed_in_client(app, email: str, password: str) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100", follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    response = client.post(
        "/auth/local/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    return client


def test_connection_api_create_update_delete_records_integration_events(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    service, connections, secrets, plugin = make_service()
    plugin.scope_text = "role: fake-reader"
    auth_store = MemoryAuthStore()
    auth_store.set_org_sign_in(ORG, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(
        settings,
        auth_store,
        ORG,
        secret_store=secrets,
        connection_store=connections,
        connection_service=service,
        audit_store=auth_store.db,
    )
    assert check_route_permissions(app) == []
    admin_user = auth_store.create_local_user(
        ORG, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
    )
    auth_store.create_local_user(ORG, "member@example.test", hash_password("member-pass-1234"), role="member")
    admin = _signed_in_client(app, "admin@example.test", "admin-pass-1234")
    member = _signed_in_client(app, "member@example.test", "member-pass-1234")

    body = {
        "name": "api-fake",
        "plugin": "fake",
        "environments": ["prod"],
        "config": {"url": "https://fake.example"},
        "credentials": {"read": "good-token-MARKER-7d31"},
    }
    created = admin.post(
        "/api/v1/connections", json=body, headers={"X-CSRF-Token": admin.cookies.get("cinipal_csrf", "")},
    )
    assert created.status_code == 200, created.text
    connection_id = created.json()["id"]
    created_events = _lifecycle(auth_store.db, "integration.created")
    assert len(created_events) == 1
    _assert_fields(
        created_events[0],
        connection_id=connection_id,
        name="api-fake",
        plugin="fake",
        created_by=admin_user.id,
    )

    rotated = admin.post(
        f"/api/v1/connections/{connection_id}/rotate",
        json={"credentials": {"read": "good-token-MARKER-7d31"}},
        headers={"X-CSRF-Token": admin.cookies.get("cinipal_csrf", "")},
    )
    assert rotated.status_code == 200, rotated.text
    updated_events = _lifecycle(auth_store.db, "integration.updated")
    assert len(updated_events) == 1
    _assert_fields(
        updated_events[0],
        connection_id=connection_id,
        name="api-fake",
        plugin="fake",
        created_by=admin_user.id,
    )

    path = f"/api/v1/connections/{connection_id}"
    assert member.delete(path, headers={"X-CSRF-Token": member.cookies.get("cinipal_csrf", "")}).status_code == 403
    deleted = admin.delete(path, headers={"X-CSRF-Token": admin.cookies.get("cinipal_csrf", "")})
    assert deleted.status_code == 204, deleted.text
    assert connections.get_connection(connection_id, org_id=ORG) is None
    deleted_events = _lifecycle(auth_store.db, "integration.deleted")
    assert len(deleted_events) == 1
    _assert_fields(
        deleted_events[0],
        connection_id=connection_id,
        name="api-fake",
        plugin="fake",
        created_by=admin_user.id,
    )
