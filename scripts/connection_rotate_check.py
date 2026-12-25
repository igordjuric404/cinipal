#!/usr/bin/env python3
"""Unlocked live check for M09-01 connection registry creation and live secret rotation."""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from common.integration_registry import IntegrationRegistry
from secrets_store import MemorySecretRepo, SecretStore


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        crypto = EnvelopeCrypto(LocalFileKekProvider(Path(td) / "kek.key"))
        secret_store = SecretStore(crypto, MemorySecretRepo())
        reg = IntegrationRegistry(secret_store=secret_store)
        org_id = str(uuid.uuid4())

        conn = reg.create(
            org_id,
            type="grafana",
            create_flag=True,
            secret_ref="grafana-prod-token",
            connection={"url": "https://grafana.internal"},
            environment="prod",
            status="connected",
            secret_value="glsa_initial_token_0001",
        )
        assert reg.read_secret(org_id, conn.id) == b"glsa_initial_token_0001"

        conn, new_ver = reg.rotate_secret(org_id, conn.id, "glsa_rotated_token_0002")
        assert new_ver == 2
        assert reg.read_secret(org_id, conn.id) == b"glsa_rotated_token_0002"
        print(f"OK: connection={conn.id} rotated to v{new_ver} with no restart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
