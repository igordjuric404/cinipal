"""M11-11: encrypt/decrypt round trip and ciphertext-only MCP token storage."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.plugins import built_in_plugins
from connectors.service import ConnectionService
from connectors.store import InMemoryConnectionStore
from secrets_store.store import MemorySecretRepo, SecretStore
from tests.test_mcp_client import ADMIN, HOST, ORG, stub_server
from tools.mcp_client import STREAMABLE_HTTP
from tools.mcp_servers import MemoryMcpServerStore, record_from_connection

TOKEN = "oauth-access-MARKER-91af"
REFRESH = "oauth-refresh-MARKER-91af"


def _store():
    kek = Path(tempfile.mkdtemp(prefix="cinipal-cred-")) / "test.kek"
    repo = MemorySecretRepo()
    crypto = EnvelopeCrypto(LocalFileKekProvider(kek))
    return SecretStore(crypto, repo), repo, crypto


def test_encrypt_and_decrypt_round_trip():
    store, repo, crypto = _store()
    conn_id = "00000000-0000-4000-8000-0000000000c1"
    version = store.put(ORG, conn_id, "mcp_auth", TOKEN, name="OAUTH_TOKEN")
    assert store.get_for_use(version.secret_id, "mcp_client", org_id=ORG) == TOKEN.encode()
    raw = repo.get_by_id(version.secret_id)
    assert raw is not None
    assert TOKEN.encode() not in raw.ciphertext
    plain = crypto.decrypt_with_key(ORG, "secret", raw.id, raw.key_id, raw.ciphertext)
    assert plain == TOKEN.encode()


def test_mcp_server_row_and_token_store_hold_ciphertext_only():
    store, repo, _crypto = _store()
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    servers = MemoryMcpServerStore()
    service = ConnectionService(connections, store, built_in_plugins(), mcp_servers=servers)
    with stub_server() as (url, _state):
        result = service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": url, "transport": STREAMABLE_HTTP, "auth": {"type": "none"}},
        )
        store.put(ORG, result.connection.id, "mcp_auth", json.dumps({
            "access_token": TOKEN, "refresh_token": REFRESH,
        }), name="OAUTH_TOKEN")
        current = servers.get(ORG, result.connection.id)
        servers.upsert(record_from_connection(
            result.connection,
            credential_ref=(current.credential_ref if current is not None else "OAUTH_TOKEN"),
            health=current.health if current is not None else "healthy",
        ))

    row = servers.get(ORG, result.connection.id)
    assert row is not None
    dumped = json.dumps(row.public_dict())
    assert TOKEN not in dumped and REFRESH not in dumped
    assert TOKEN not in json.dumps(result.connection.config)
    secret_rows = repo.list_for_connection(result.connection.id, org_id=ORG)
    assert secret_rows
    for secret in secret_rows:
        blob = secret.ciphertext
        assert TOKEN.encode() not in blob
        assert REFRESH.encode() not in blob
