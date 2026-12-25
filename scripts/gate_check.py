#!/usr/bin/env python3
"""Live check for the M02-06 execution gate: blocked and write-off cases on a synthetic connection.

Run with the demo stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/gate_check.py

Runs M03's policy check against the Postgres registry, connection and proposal rows of one
synthetic org, inside the connector image. It sends nothing to any service.
"""

from __future__ import annotations

import os
import subprocess
import sys

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip() or "postgresql://cinipal:cinipal@postgres:5432/cinipal"

CHECK_CODE = r"""
import os
import uuid

from app.actor import ActorResult
from app.policy import check, policy_store_for_store
from app.store import PostgresStore, create_org, investigations, migrate, proposals
from connectors.store import PostgresConnectionStore
from tools.registry import ToolSpec, registry_for_store

url = os.environ["DATABASE_URL"]
migrate.apply_migrations(url)
store = PostgresStore(url)
tag = uuid.uuid4().hex[:8]
org = create_org(store, f"gate-check-{tag}")["id"]
connections = PostgresConnectionStore(url)
connection = connections.create_connection(
    org, f"gate-check-{tag}", "orders-sync", (), {"base_url": "http://synthetic.invalid"}, write_enabled=True,
)
registry = registry_for_store(store)
tool = registry.register(ToolSpec(org_id=org, connection_id=connection.id, name="synthetic_fix", kind="write",
                                  classified_by="plugin"))
policies = policy_store_for_store(store)
investigation = investigations.create_investigation(store, org)
args = {"action": "synthetic_fix", "target": "synthetic", "params": {"pool": "a"}}
proposals.create_proposal(store, org, proposal_id=f"gate-{tag}", investigation_id=investigation["id"],
                          slack_channel_id=f"C{tag}", slack_ts="1.1", **args)
record = proposals.get_proposal(store, org, f"gate-{tag}")
actor = ActorResult(mapped=True, is_bot=False, user_id="gate-check", org_id=org, role="member", can_approve=True)


def gate(stage, sent=args):
    return check(stage, registry.find_by_name(org, connection.id, "synthetic_fix"), org, actor=actor,
                 policies=policies, registry=registry, connection_store=connections, approved=True,
                 action_args=sent, approval_record=record)


def set_write(enabled):
    connections.update_connection(
        connection.id, org, name=connection.name, plugin=connection.plugin,
        environments=connection.environments, config=connection.config, status=connection.status,
        write_enabled=enabled,
    )


failures = []


def expect(label, res, reason=None):
    got = None if not res.denied else res.reason
    print(f"{'PASS' if got == reason else 'FAIL'}: {label}: {got or 'allowed'}")
    if got != reason:
        failures.append(label)


expect("write on, approve", gate("approve"))
expect("write on, run", gate("run"))
expect("changed params, run", gate("run", {**args, "params": {"pool": "b"}}), "args_hash_mismatch")
set_write(False)
expect("write off, approve", gate("approve"), "connection_write_disabled")
expect("write off, run", gate("run"), "connection_write_disabled")
set_write(True)
registry.set_permission(tool.id, "blocked", org_id=org)
expect("blocked, approve", gate("approve"), "tool_blocked")
expect("blocked, run", gate("run"), "tool_blocked")
if not failures:
    print("GATE_CHECK_OK")
"""


def main() -> int:
    inspect = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True)
    if inspect.returncode != 0:
        print(f"Environment not ready: image {IMAGE} does not exist; run make up.", file=sys.stderr)
        return 2
    cmd = [
        "docker", "run", "--rm", "-i", "--network", NETWORK, "-e", f"DATABASE_URL={DATABASE_URL}",
        IMAGE, "python", "-",
    ]
    proc = subprocess.run(cmd, input=CHECK_CODE, text=True, capture_output=True)
    print(proc.stdout, end="")
    if proc.returncode != 0 or "GATE_CHECK_OK" not in proc.stdout:
        print(proc.stderr, file=sys.stderr, end="")
        print("FAIL gate live check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
