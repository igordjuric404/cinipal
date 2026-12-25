"""$.load.<NAME> header placeholders (M02-04): exact names, no send on failure, no value in any text."""

import io
import json
import logging
import uuid

import pytest
from app import outbound
from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store import audit as store_audit
from stub_http import recording_server

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from secrets_store import CallerNotAllowedError, MemorySecretRepo, SecretStore, SecretStoreError
from tools.inject import (
    InjectionError,
    ScrubbedTransportError,
    placeholder_names,
    resolve_read_headers,
    resolve_write_headers,
)

MARKER = "marker-value-7f3a9c"
CONN = str(uuid.uuid4())


@pytest.fixture
def secrets(tmp_path):
    return SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek")), MemorySecretRepo())


def send(store, url, injection, **kwargs):
    client = outbound.OutboundClient(store, DEFAULT_ORG_ID, **kwargs)
    return client.request("POST", url, integration_key="stub", injection=injection, result_limit=4096)


def test_placeholder_is_replaced_on_the_wire_and_the_value_is_nowhere_else(secrets, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    secrets.put(DEFAULT_ORG_ID, CONN, "read", MARKER, name="TOKEN")
    secrets.put(DEFAULT_ORG_ID, CONN, "read", "tenant-9", name="TENANT")
    injection = resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {
        "Authorization": "$.load.TOKEN", "X-Alt": "Bearer $.load.TOKEN", "X-Tenant": "$.load.TENANT", "X-Plain": "a",
    })
    store = MemoryStore()
    with recording_server() as (url, received):
        response = send(store, url, injection)
    [request] = received
    assert request["headers"]["authorization"] == MARKER
    assert request["headers"]["x-alt"] == f"Bearer {MARKER}"
    assert request["headers"]["x-tenant"] == "tenant-9"
    assert request["headers"]["x-plain"] == "a"
    assert MARKER.encode() not in response.body and b"[redacted]" in response.body
    logged = capsys.readouterr()
    rows = json.dumps(store_audit.list_audit_events(store, DEFAULT_ORG_ID), default=str)
    assert MARKER not in repr(injection) + logged.out + logged.err + caplog.text + rows


@pytest.mark.parametrize("template", [
    "$.load.token", "$.load.TOKEN2", "$.load.TOKE", "$.load.TOKEN-2", "$.load.TOKEN.x", "$.load.", "$.load",
    "$.LOAD.TOKEN", "Bearer $.load.TOKEN,$.load.TOKEN",
])
def test_a_placeholder_that_is_not_an_exact_name_fails(secrets, template):
    secrets.put(DEFAULT_ORG_ID, CONN, "read", MARKER, name="TOKEN")
    with pytest.raises(InjectionError) as caught:
        resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": template})
    assert MARKER not in str(caught.value)


def test_a_secret_of_another_connection_or_org_does_not_match(secrets):
    secrets.put(DEFAULT_ORG_ID, str(uuid.uuid4()), "read", MARKER)
    secrets.put(str(uuid.uuid4()), CONN, "read", MARKER)
    with pytest.raises(InjectionError):
        resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"})


@pytest.mark.parametrize("value", ["   ", f"{MARKER}\n", f"{MARKER}\r\nX-Evil: 1", f"{MARKER}é"])
def test_an_empty_or_unsendable_value_is_an_error_without_the_value(secrets, value):
    secrets.put(DEFAULT_ORG_ID, CONN, "read", value)
    with pytest.raises(InjectionError) as caught:
        resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"})
    assert MARKER not in repr(caught.value)


def test_the_read_path_cannot_load_a_write_secret(secrets):
    version = secrets.put(DEFAULT_ORG_ID, CONN, "write", MARKER)
    with pytest.raises(CallerNotAllowedError):
        secrets.get_for_use(version.secret_id, "tool_server")
    with pytest.raises(InjectionError):
        resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"})
    assert resolve_write_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"}).longest_value


def test_a_transport_error_that_quotes_the_value_is_replaced(secrets, capsys):
    secrets.put(DEFAULT_ORG_ID, CONN, "read", MARKER)
    injection = resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"})

    def transport(req, timeout):
        try:
            raise ValueError(f"bad header {req.get_header('Authorization')}")
        except ValueError as exc:
            raise OSError("send failed") from exc

    store = MemoryStore()
    with pytest.raises(ScrubbedTransportError) as caught:
        send(store, "http://stub.test", injection, transport=transport)
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    rows = json.dumps(store_audit.list_audit_events(store, DEFAULT_ORG_ID), default=str)
    assert MARKER not in str(caught.value) + rows + capsys.readouterr().out


def test_an_unrelated_transport_error_keeps_its_type(secrets):
    injection = resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {})

    def transport(req, timeout):
        raise ConnectionRefusedError("refused")

    with pytest.raises(ConnectionRefusedError):
        send(MemoryStore(), "http://stub.test", injection, transport=transport)


@pytest.mark.parametrize("limit", range(1, 80, 3))
def test_a_value_cut_by_the_result_limit_is_still_removed(secrets, limit):
    secrets.put(DEFAULT_ORG_ID, CONN, "read", MARKER)
    injection = resolve_read_headers(secrets, DEFAULT_ORG_ID, CONN, {"Authorization": "$.load.TOKEN"})
    echo = f"{MARKER} {MARKER} {MARKER} {MARKER}".encode()
    body = outbound._read_result(io.BytesIO(echo), limit, injection)
    assert len(body) <= limit and MARKER[:4].encode() not in body


def test_placeholder_names_are_listed_once_and_header_names_are_not_templates():
    assert placeholder_names({"A": "$.load.X $.load.Y", "B": "$.load.X"}) == ["X", "Y"]
    with pytest.raises(InjectionError):
        placeholder_names({"$.load.X": "a"})


def test_names_version_and_roll_back_on_their_own(secrets):
    first = secrets.put(DEFAULT_ORG_ID, CONN, "read", "a1", name="A")
    secrets.put(DEFAULT_ORG_ID, CONN, "read", "b1", name="B")
    second = secrets.put(DEFAULT_ORG_ID, CONN, "read", "a2", name="A")

    def active(name):
        record = secrets.active_secret(CONN, "read", name=name)
        return record and secrets.get_for_use(record.id, "tool_server")

    assert (active("A"), active("B"), active("a")) == (b"a2", b"b1", None)
    secrets.rollback(CONN, "read", name="A")
    assert (active("A"), active("B")) == (b"a1", b"b1")
    secrets.activate(second)
    assert (active("A"), active("B")) == (b"a2", b"b1")
    assert first.secret_id != second.secret_id
    secrets.revoke_all(CONN)
    assert (active("A"), active("B")) == (None, None)


@pytest.mark.parametrize("name", ["", "1A", "A-B", "A B", "A\n", None])
def test_a_secret_name_must_fit_the_placeholder_form(secrets, name):
    with pytest.raises(SecretStoreError):
        secrets.put(DEFAULT_ORG_ID, CONN, "read", MARKER, name=name)
