"""M02-14: the authentication methods of MCP connections. Stub servers on 127.0.0.1 only."""

import base64
import hashlib
import json
import logging
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

import pytest
from fastapi.testclient import TestClient

from connectors.service import ConnectionValidationError
from connectors.store import InMemoryConnectionStore
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from tests.test_mcp_client import ADMIN, HOST, ORG, Clock, allow, service_for, state_of
from tools.mcp_auth import (
    OAUTH_TOKEN_SECRET_NAME,
    ClientCredentialsAuth,
    McpAuthError,
    OAuthSecrets,
    TokenCache,
)
from tools.mcp_client import STREAMABLE_HTTP, McpClient
from tools.mcp_sync import McpSync
from tools.registry import InMemoryToolRegistry

SECRET = "mcp-secret-MARKER-5b1e"
CALLBACK = "/auth/mcp-oauth/callback"


class Stub:
    """An MCP server, token endpoint and authorization server on one port."""

    def __init__(self):
        self.requests = []  # (method, path, headers, body)
        self.required = None  # the Authorization value /mcp demands
        self.expires_in = 3600
        self.issued = 0
        self.registrations = []
        self.challenges = {}
        self.tools = ["echo"]
        self.echo_credentials = False
        self.metadata_extra = {}

    def bodies(self, path):
        return [body for _method, seen, _headers, body in self.requests if seen == path]

    def headers(self, path="/mcp"):
        return [headers for _method, seen, headers, _body in self.requests if seen == path]

    def token(self, form):
        if form["grant_type"] == "authorization_code":
            verifier = form["code_verifier"]
            digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            if digest != self.challenges.get(form["code"]):
                return 400, {"error": "invalid_grant"}
        self.issued += 1
        return 200, {"access_token": f"access-{self.issued}", "token_type": "Bearer",
                     "expires_in": self.expires_in, "refresh_token": f"refresh-{self.issued}"}


@contextmanager
def stub_server():
    stub = Stub()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            stub.requests.append(("GET", self.path, dict(self.headers), None))
            base = f"http://{HOST}:{server.server_port}"
            if self.path.startswith("/.well-known/oauth-protected-resource"):
                return self._json(200, {"resource": f"{base}/mcp", "authorization_servers": [base]})
            if self.path.startswith("/.well-known/oauth-authorization-server"):
                return self._json(200, {
                    "issuer": base, "authorization_endpoint": f"{base}/authorize",
                    "token_endpoint": f"{base}/token", "registration_endpoint": f"{base}/register",
                    "code_challenge_methods_supported": ["S256"], **stub.metadata_extra,
                })
            self._json(404, {})

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
            form = self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded")
            body = dict(parse_qsl(raw)) if form else json.loads(raw)
            stub.requests.append(("POST", self.path, dict(self.headers), body))
            if self.path == "/register":
                stub.registrations.append(body)
                return self._json(201, {**body, "client_id": "client-1"})
            if self.path == "/token":
                return self._json(*stub.token(body))
            if stub.required is not None and self.headers.get("Authorization") != stub.required:
                return self._json(401, {})
            if "id" not in body:
                return self._json(202, None)
            reply = {"jsonrpc": "2.0", "id": body["id"], "result": {}}
            if body["method"] == "tools/list":
                reply["result"] = {"tools": [{"name": name} for name in stub.tools]}
            elif body["method"] == "tools/call":
                seen = self.headers.get("Authorization", "") if stub.echo_credentials else "done"
                reply["result"] = {"content": [{"type": "text", "text": seen}]}
            self._json(200, reply)

        def _json(self, status, value):
            data = b"" if value is None else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((HOST, 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stub.base = f"http://{HOST}:{server.server_port}"
    stub.url = f"{stub.base}/mcp"
    try:
        yield stub
    finally:
        server.shutdown()
        server.server_close()


def connection_store():
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    return connections


def approve(connections, connection_id, url):
    connections.add_destination(ORG, connection_id, host=HOST, port=urlsplit(url).port, scheme="http",
                                approved_by=ADMIN)


def save(service, stub, auth, *, secret=SECRET):
    result = service.save(
        ORG, name="ext", plugin_id="mcp", config={"url": stub.url, "transport": STREAMABLE_HTTP, "auth": auth},
        credentials={"mcp_auth": secret} if secret else None,
    )
    approve(service.connections, result.connection.id, stub.url)
    return result


def sync_for(service):
    return McpSync(service.connections, InMemoryToolRegistry(), secret_store=service.secret_store, refresh_s=600,
                   clock=Clock())


HEADER_METHODS = [
    ({"type": "token", "token": "$.load.TOKEN"}, "Authorization", f"Bearer {SECRET}"),
    ({"type": "custom_header", "header": "X-Api-Key", "value": "$.load.TOKEN"}, "X-Api-Key", SECRET),
]


@pytest.mark.parametrize("auth,header,expected", HEADER_METHODS)
def test_token_and_custom_header_send_the_header_and_never_log_the_secret(auth, header, expected, caplog):
    caplog.set_level(logging.DEBUG)
    with stub_server() as stub:
        service = service_for(connection_store())
        result = save(service, stub, auth)
        sync = sync_for(service)
        sync.run_due()
        with sync.client(service.connections.get_connection(result.connection.id)) as client:
            client.call("echo")
    assert result.health.ok
    assert stub.headers() and all(headers[header] == expected for headers in stub.headers())
    health = service.connections.latest_health(ORG, result.connection.id)
    assert SECRET not in caplog.text + health.detail_redacted + repr(result) + json.dumps(result.connection.config)


def test_none_sends_no_credential():
    with stub_server() as stub:
        service = service_for(connection_store())
        assert save(service, stub, {"type": "none"}, secret=None).health.ok
    assert all("Authorization" not in headers for headers in stub.headers())


def test_a_server_that_echoes_the_credential_cannot_hand_it_to_the_caller():
    with stub_server() as stub:
        stub.echo_credentials = True
        service = service_for(connection_store())
        row = save(service, stub, HEADER_METHODS[0][0]).connection
        with sync_for(service).client(row) as client:
            result = client.call("echo")
    assert SECRET not in json.dumps(result)
    assert result["content"][0]["text"] == "Bearer [redacted]"


def test_the_credential_is_not_sent_to_another_origin():
    with stub_server() as stub, stub_server() as other:
        service = service_for(connection_store())
        row = save(service, stub, HEADER_METHODS[0][0]).connection
        client = sync_for(service).client(row)
        client._check_url = allow
        client._connect()
        client._send("POST", other.url, {}, {"jsonrpc": "2.0", "method": "x"}).close()
        client.close()
    assert "Authorization" not in other.headers()[0]


def test_a_rejected_token_leaves_the_connection_unhealthy():
    with stub_server() as stub:
        stub.required = "Bearer something-else"
        service = service_for(connection_store())
        result = save(service, stub, HEADER_METHODS[0][0])
    assert not result.health.ok
    assert result.connection.status == "unhealthy"
    assert SECRET not in result.health.detail


@pytest.mark.parametrize("auth", [
    {"type": "token", "token": SECRET},
    {"type": "custom_header", "header": "X-Key", "value": SECRET},
    {"type": "custom_header", "header": "Bad Header", "value": "$.load.TOKEN"},
    {"type": "oidc_client_credentials", "token_url": "http://x/t", "client_id": "c", "client_secret": SECRET},
    {"type": "oidc_client_credentials", "client_id": "c", "client_secret": "$.load.TOKEN"},
    {"type": "basic"},
    {"type": "none", "token": "$.load.TOKEN"},
    {},
])
def test_a_bad_auth_object_is_refused_on_save(auth):
    connections = connection_store()
    with pytest.raises(ConnectionValidationError) as error:
        service_for(connections).save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP, "auth": auth},
        )
    assert SECRET not in str(error.value)
    assert connections.list_connections(ORG) == []


def oidc_auth(stub):
    return {"type": "oidc_client_credentials", "token_url": f"{stub.base}/token", "client_id": "cinipal",
            "client_secret": "$.load.TOKEN", "scope": "mcp.read"}


def test_client_credentials_token_is_reused_until_expiry_then_fetched_again():
    clock = Clock()
    with stub_server() as stub:
        stub.expires_in = 300
        auth = ClientCredentialsAuth(
            oidc_auth(stub), lambda _templates: {"secret": SECRET}, scope_key=(ORG, "c"), check_url=allow,
            timeout_s=5, clock=clock, cache=TokenCache(),
        )
        with McpClient(stub.url, STREAMABLE_HTTP, check_url=allow, timeout_s=5, auth=auth) as client:
            for now, fetched in ((0, 1), (239, 1), (240, 2), (479, 2), (480, 3), (800, 4)):
                clock.now = now
                client.list_tools()
                assert len(stub.bodies("/token")) == fetched, now
                assert stub.headers()[-1]["Authorization"] == f"Bearer access-{fetched}"
    assert stub.bodies("/token")[0] == {"grant_type": "client_credentials", "scope": "mcp.read"}
    basic = base64.b64encode(f"cinipal:{SECRET}".encode()).decode()
    assert stub.headers("/token")[0]["Authorization"] == f"Basic {basic}"


def test_client_credentials_connection_from_save_to_sync(caplog):
    caplog.set_level(logging.DEBUG)
    with stub_server() as stub:
        service = service_for(connection_store())
        result = save(service, stub, oidc_auth(stub))
        row = service.connections.get_connection(result.connection.id)
        sync = sync_for(service)
        sync.run_due()
    assert result.health.ok, result.health.detail
    assert row.status == "healthy"
    assert len(stub.bodies("/token")) == 1
    assert SECRET not in caplog.text and "access-1" not in caplog.text


def test_the_token_endpoint_must_be_an_approved_destination():
    with stub_server() as stub, stub_server() as other:
        service = service_for(connection_store())
        row = save(service, stub, HEADER_METHODS[0][0]).connection
        row = service.connections.update_connection(
            row.id, ORG, name=row.name, plugin=row.plugin, environments=row.environments,
            config={**row.config, "auth": oidc_auth(other)},
        )
        with pytest.raises(PermissionError), sync_for(service).client(row) as client:
            client.list_tools()
    assert other.requests == []


class App:
    """The control app with an OAuth MCP connection to the stub server."""

    def __init__(self, stub, tmp_path):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.connections = connection_store()
        self.service = service_for(self.connections)
        self.auth_store = MemoryAuthStore()
        self.auth_store.set_org_sign_in(ORG, local_sign_in_enabled=True)
        for role in ("admin", "member"):
            self.auth_store.create_local_user(ORG, f"{role}@example.test", hash_password("pass-word-1234"), role=role)
        settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
        self.app = create_app(
            settings, self.auth_store, ORG, secret_store=self.service.secret_store,
            connection_store=self.connections, connection_service=self.service,
        )
        self.saved = save(self.service, stub, {"type": "oauth"}, secret=None)
        self.id = self.saved.connection.id
        self.start_path = f"/connections/{self.id}/oauth/start"
        self.secrets = OAuthSecrets(self.service.secret_store, ORG, self.id)

    def client(self):
        return TestClient(self.app, base_url="http://localhost:3100", follow_redirects=False)

    def sign_in(self, role="admin"):
        client = self.client()
        client.get("/auth/providers")
        client.headers["X-CSRF-Token"] = client.cookies.get("cinipal_csrf", "")
        response = client.post("/auth/local/login",
                               json={"email": f"{role}@example.test", "password": "pass-word-1234"})
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = client.cookies.get("cinipal_csrf", "")
        return client

    def authorize(self, stub, user, code="code-1"):
        """Start the flow and play the user's approval at the authorization server."""
        response = user.post(self.start_path)
        assert response.status_code == 200, response.text
        query = dict(parse_qsl(urlsplit(response.json()["authorization_url"]).query))
        stub.challenges[code] = query["code_challenge"]
        return response, query


def test_oauth_start_is_refused_for_a_non_ui_caller(tmp_path):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        assert check_route_permissions(app.app) == []
        admin = app.sign_in()
        key = admin.post("/api/v1/keys", json={"name": "script", "kind": "api"})
        stub.requests.clear()

        assert app.client().post(app.start_path).status_code == 401
        bearer = {"Authorization": f"Bearer {key.json().get('key', 'cnp_invalid')}"}
        for path in (app.start_path, f"/api/v1{app.start_path}"):
            response = app.client().post(path, headers=bearer)
            assert response.status_code in (401, 403), response.text
        assert app.sign_in("member").post(app.start_path).status_code == 403
    assert stub.requests == []


def test_oauth_uses_pkce_and_registers_once(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    with stub_server() as stub:
        app = App(stub, tmp_path)
        # Not authorized yet: saved, but not claimed healthy, and nothing was sent.
        assert app.saved.health.pending and app.saved.connection.status == "unverified"
        assert app.connections.latest_health(ORG, app.id) is None
        assert stub.requests == []
        admin = app.sign_in()

        response, query = app.authorize(stub, admin)
        assert response.json()["authorization_url"].startswith(f"{stub.base}/authorize?")
        assert query["code_challenge_method"] == "S256"
        assert query["redirect_uri"] == f"http://localhost:3100{CALLBACK}"
        assert (query["client_id"], query["resource"]) == ("client-1", stub.url)
        cookie = response.headers["set-cookie"]
        assert "cinipal_mcp_oauth=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie

        stub.required = "Bearer access-1"
        # The browser returns from another site, so without the strict session cookie.
        browser = app.client()
        browser.cookies.set("cinipal_mcp_oauth", admin.cookies.get("cinipal_mcp_oauth"))
        done = browser.get(CALLBACK, params={"code": "code-1", "state": query["state"]})
        assert done.status_code == 200, done.text
        assert done.json() == {"connection_id": app.id, "authorized": True, "healthy": True}
        [exchange] = stub.bodies("/token")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(exchange["code_verifier"].encode()).digest())
        assert challenge.rstrip(b"=").decode() == query["code_challenge"]
        assert 43 <= len(exchange["code_verifier"]) <= 128

        # A state works once.
        assert browser.get(CALLBACK, params={"code": "code-1", "state": query["state"]}).status_code == 400

        stub.required = None
        _response, again = app.authorize(stub, admin, "code-2")
        assert again["code_challenge"] != query["code_challenge"]
        assert len(stub.registrations) == 1
        assert stub.registrations[0]["redirect_uris"] == [f"http://localhost:3100{CALLBACK}"]

    record = app.secrets.load(OAUTH_TOKEN_SECRET_NAME)
    assert (record["access_token"], record["refresh_token"]) == ("access-1", "refresh-1")
    stored = app.service.secret_store.repo.list_for_connection(app.id, org_id=ORG)
    assert {row.purpose for row in stored} == {"mcp_auth"}
    for secret in ("access-1", "refresh-1", exchange["code_verifier"]):
        assert secret not in caplog.text + done.text


def test_oauth_callback_needs_the_browser_that_started_the_flow(tmp_path):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        _response, query = app.authorize(stub, app.sign_in())
        params = {"code": "code-1", "state": query["state"]}
        assert app.client().get(CALLBACK, params=params).status_code == 400
        other = app.client()
        other.cookies.set("cinipal_mcp_oauth", "someone-else")
        assert other.get(CALLBACK, params=params).status_code == 400
    assert stub.bodies("/token") == []


@pytest.mark.parametrize("extra", [
    {"code_challenge_methods_supported": ["plain"]}, {"issuer": "http://evil.example"},
    {"registration_endpoint": None},
])
def test_oauth_refuses_an_unsuitable_authorization_server(tmp_path, extra):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        stub.metadata_extra = extra
        response = app.sign_in().post(app.start_path)
    assert response.status_code == 412, response.text
    assert stub.registrations == []


def _stored_token(app, stub, **changes):
    record = {
        "server_url": stub.url, "token_endpoint": f"{stub.base}/token", "client_id": "client-1",
        "client_secret": None, "auth_method": "none", "access_token": "old-access",
        "refresh_token": "old-refresh", "expires_at": 1.0, **changes,
    }
    app.secrets.save(OAUTH_TOKEN_SECRET_NAME, record)


def test_an_expired_oauth_token_is_refreshed_and_stored(tmp_path):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        _stored_token(app, stub)
        row = app.connections.get_connection(app.id)
        with sync_for(app.service).client(row) as client:
            client.list_tools()
    [refresh] = stub.bodies("/token")
    assert (refresh["grant_type"], refresh["refresh_token"]) == ("refresh_token", "old-refresh")
    assert stub.headers()[-1]["Authorization"] == "Bearer access-1"
    assert app.secrets.load(OAUTH_TOKEN_SECRET_NAME)["refresh_token"] == "refresh-1"


def test_an_oauth_token_is_only_sent_to_the_server_it_was_issued_for(tmp_path):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        _stored_token(app, stub, server_url=f"{stub.base}/other", expires_at=None)
        sync = sync_for(app.service)
        with pytest.raises(McpAuthError), sync.client(app.connections.get_connection(app.id)) as client:
            client.list_tools()
    assert stub.requests == []


def test_an_unauthorized_oauth_connection_says_so(tmp_path):
    with stub_server() as stub:
        app = App(stub, tmp_path)
        sync_for(app.service).run_due()
    status, detail = state_of(app.connections, app.id)
    assert status == "unhealthy" and "OAuth authorization is required" in detail
    assert stub.requests == []
