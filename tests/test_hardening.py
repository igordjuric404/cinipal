"""Unit tests for M17-04 container hardening (REQ-INT-021)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))

from app.agent import docker_command  # noqa: E402


def _service_block(compose_path: Path, service_name: str) -> str:
    """Extract the indented YAML block for a single service from a compose file."""
    lines = compose_path.read_text(encoding="utf-8").splitlines()
    in_services = False
    collecting = False
    block: list[str] = []
    for line in lines:
        if re.match(r"^services:\s*$", line):
            in_services = True
            continue
        if in_services and re.match(r"^\S", line):
            break
        if in_services and re.match(rf"^  {re.escape(service_name)}:\s*$", line):
            collecting = True
            block.append(line)
            continue
        if collecting:
            if re.match(r"^  [A-Za-z0-9_-]+:\s*$", line):
                break
            block.append(line)
    assert block, f"Service {service_name!r} not found in {compose_path}"
    return "\n".join(block)


def test_first_party_dockerfiles_run_as_uid_gid_1000() -> None:
    for rel in ("demo/Dockerfile", "standin/Dockerfile", "control/Dockerfile"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert re.search(r"^USER\s+1000:1000\s*$", text, re.MULTILINE), f"{rel} must set USER 1000:1000"

    # standin writes to /data volume, so /data must be owned by 1000:1000 in the image layer.
    standin_df = (ROOT / "standin/Dockerfile").read_text(encoding="utf-8")
    assert "chown 1000:1000 /data" in standin_df


def test_compose_services_enforce_hardening_keys() -> None:
    strict_targets = [
        (ROOT / "demo/compose.yml", "orders-sync"),
        (ROOT / "standin/compose.yml", "standin"),
        (ROOT / "control/compose.yml", "web"),
    ]
    for path, svc in strict_targets:
        block = _service_block(path, svc)
        assert re.search(r'^\s+user:\s*"?1000:1000"?\s*$', block, re.MULTILINE), f"{svc} missing user: 1000:1000"
        assert "cap_drop:" in block and re.search(r"^\s+-\s+ALL\s*$", block, re.MULTILINE), f"{svc} missing cap_drop: ALL"
        assert "security_opt:" in block and "no-new-privileges:true" in block, f"{svc} missing no-new-privileges:true"
        assert re.search(r"^\s+read_only:\s*true\s*$", block, re.MULTILINE), f"{svc} missing read_only: true"

    # Documented exceptions still drop ALL capabilities and disable privilege escalation.
    for path, svc in (
        (ROOT / "connector/compose.yml", "connector"),
        (ROOT / "db/compose.yml", "postgres"),
    ):
        block = _service_block(path, svc)
        assert "cap_drop:" in block and re.search(r"^\s+-\s+ALL\s*$", block, re.MULTILINE), f"{svc} missing cap_drop: ALL"
        assert "security_opt:" in block and "no-new-privileges:true" in block, f"{svc} missing no-new-privileges:true"


def test_agent_docker_command_drops_caps_and_prevents_escalation() -> None:
    cmd = docker_command("C123", "investigate", "cinipal-agent-C123-investigate-1")
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd


def test_runner_accepts_only_the_application_launch_shape():
    from app.agent_runner import OWNER_LABEL, allowed_command

    args = docker_command("C123", "investigate", "cinipal-agent-C123-investigate-1")[1:]
    parsed, managed_names = allowed_command(args)
    assert parsed[:3] == ["run", "--label", OWNER_LABEL]
    assert managed_names == []
    wrong_network = list(args)
    wrong_network[wrong_network.index("--network") + 1] = "other-network"
    with pytest.raises(ValueError):
        allowed_command(wrong_network)
    compose = (ROOT / "connector/compose.yml").read_text()
    assert "/var/run/docker.sock" not in compose.split("  agent-runner:", 1)[0]


def test_deploy_doc_records_connector_exception() -> None:
    deploy_doc = (ROOT / "docs/deploy.md").read_text(encoding="utf-8")
    assert "Container hardening and exceptions" in deploy_doc
    assert "connector" in deploy_doc
    assert "/var/run/docker.sock" in deploy_doc
