"""M17-01: key-encryption-key material must never enter an agent container."""

import re
from pathlib import Path

from app.agent import docker_command

ROOT = Path(__file__).resolve().parent.parent
KEY_TARGET = "/run/secrets/cinipal_kek"


def _service_block(path: Path, service: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if re.fullmatch(rf"  {re.escape(service)}:\s*", line)), None)
    assert start is not None, f"service {service} missing from {path}"
    end = next((i for i in range(start + 1, len(lines)) if re.fullmatch(r"  [A-Za-z0-9_-]+:\s*", lines[i])), len(lines))
    return "\n".join(lines[start:end])


def test_agent_compose_service_has_no_kek_mount_or_environment():
    text = (ROOT / "agent" / "compose.yml").read_text(encoding="utf-8")
    block = _service_block(ROOT / "agent" / "compose.yml", "agent-image")
    assert "volumes:" not in block
    assert "CINIPAL_KEK" not in text
    assert "cinipal_kek" not in text


def test_runtime_agent_docker_command_has_no_kek_mount_or_environment():
    command = docker_command("C123", "investigate", "agent-test")
    rendered = "\n".join(command)
    assert "CINIPAL_KEK" not in rendered
    assert "CINIPAL_KMS_KEY_ID" not in rendered
    assert "cinipal_kek" not in rendered
    assert KEY_TARGET not in rendered
    mounts = [command[index + 1] for index, part in enumerate(command[:-1]) if part == "-v"]
    assert len(mounts) == 2
    assert all("kek" not in mount.lower() for mount in mounts)


def test_kek_bind_mount_is_read_only_and_only_for_services_that_decrypt():
    control = (ROOT / "control" / "compose.yml").read_text(encoding="utf-8")
    connector = (ROOT / "connector" / "compose.yml").read_text(encoding="utf-8")
    for text in (control, connector):
        assert f":{KEY_TARGET}:ro" in text
    assert f":{KEY_TARGET}:ro" not in (ROOT / "agent" / "compose.yml").read_text(encoding="utf-8")
