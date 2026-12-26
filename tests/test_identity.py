"""Unit tests for M17-03 per-worker identities, allowlists, read-only default, and revocation."""

from __future__ import annotations

import pytest

from tools.identities import AgentIdentityStore, IdentityError

ORG_A = "11111111-1111-1111-1111-111111111111"


def test_distinct_identity_and_token_per_turn_with_org_id():
    store = AgentIdentityStore(secret="test-secret-m17-03")
    id1, tok1 = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-1",
        turn_kind="investigate",
        connection_ids=["conn-grafana"],
    )
    id2, tok2 = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-1",
        turn_kind="verify",
        connection_ids=["conn-grafana"],
    )
    assert id1.id != id2.id
    assert tok1 != tok2
    assert id1.org_id == ORG_A
    assert id2.org_id == ORG_A
    assert id1.role == "read_only"
    assert id2.role == "read_only"


def test_allowlist_refuses_unlisted_connection():
    store = AgentIdentityStore(secret="test-secret-m17-03")
    ident, tok = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-2",
        turn_kind="investigate",
        connection_ids=["conn-loki"],
    )
    assert store.authorize_tool_call(tok, connection_id="conn-loki").id == ident.id

    with pytest.raises(IdentityError, match="allowlist"):
        store.authorize_tool_call(tok, connection_id="conn-prod-aws")


def test_write_grant_requires_policy_and_admin_role():
    store = AgentIdentityStore(secret="test-secret-m17-03")

    with pytest.raises(IdentityError, match="policy grant"):
        store.create_identity(
            org_id=ORG_A,
            worker_id="worker-3",
            turn_kind="investigate",
            connection_ids=["conn-aws"],
            role="write",
            starter_role="admin",
            write_policy_granted=False,
        )

    with pytest.raises(IdentityError, match="not admin"):
        store.create_identity(
            org_id=ORG_A,
            worker_id="worker-3",
            turn_kind="investigate",
            connection_ids=["conn-aws"],
            role="write",
            starter_role="member",
            write_policy_granted=True,
        )

    ident, tok = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-3",
        turn_kind="investigate",
        connection_ids=["conn-aws"],
        role="write",
        starter_role="admin",
        write_policy_granted=True,
    )
    assert ident.role == "write"
    assert store.authorize_tool_call(tok, connection_id="conn-aws", is_write=True).id == ident.id


def test_expiry_and_revocation_refused_on_next_call():
    store = AgentIdentityStore(secret="test-secret-m17-03")
    ident, tok = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-4",
        turn_kind="investigate",
        connection_ids=["conn-sentry"],
        ttl_s=60,
        now=1000.0,
    )
    # Valid at t=1030
    assert store.authorize_tool_call(tok, connection_id="conn-sentry", now=1030.0).id == ident.id
    # Expired at t=1061
    with pytest.raises(IdentityError, match="expired"):
        store.authorize_tool_call(tok, connection_id="conn-sentry", now=1061.0)

    # Revoked before expiry -> refused immediately
    ident2, tok2 = store.create_identity(
        org_id=ORG_A,
        worker_id="worker-4",
        turn_kind="ask",
        connection_ids=["conn-sentry"],
        ttl_s=600,
        now=1000.0,
    )
    assert store.revoke_worker("worker-4", now=1010.0) >= 1
    assert ident2.revoked_at is not None
    with pytest.raises(IdentityError, match="revoked"):
        store.authorize_tool_call(tok2, connection_id="conn-sentry", now=1020.0)
