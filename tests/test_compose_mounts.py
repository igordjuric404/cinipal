"""Compose and agent mount isolation tests for M17-01 (REQ-DEP-160).

Verifies that the KEK is never written to or mounted on any volume accessible to
agent containers.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))

from app.agent import docker_command  # noqa: E402

KEK_ENV_KEYS = ("CINIPAL_KEK_FILE", "CINIPAL_KEK_PATH", "CINIPAL_KMS_KEY_ID")
KEK_CONTAINER_PATH = "/run/secrets/cinipal_kek"


def _load_compose_files() -> list[tuple[Path, dict]]:
    paths = sorted(ROOT.glob("*/compose.yml"))
    edge = ROOT / "deploy" / "edge" / "compose.yml"
    if edge.is_file():
        paths.append(edge)
    loaded: list[tuple[Path, dict]] = []
    for path in paths:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict):
            loaded.append((path, data))
    return loaded


def _agent_docker_mounts_and_envs() -> tuple[list[str], list[str]]:
    cmd = docker_command("C_TEST", "investigate", "cinipal-agent-C_TEST-investigate-1")
    mounts: list[str] = []
    envs: list[str] = []
    i = 0
    while i < len(cmd):
        if cmd[i] in ("-v", "--volume") and i + 1 < len(cmd):
            mounts.append(cmd[i + 1])
            i += 2
            continue
        if cmd[i] in ("-e", "--env") and i + 1 < len(cmd):
            envs.append(cmd[i + 1].split("=", 1)[0])
            i += 2
            continue
        i += 1
    return mounts, envs


def test_agent_docker_command_never_mounts_kek_or_receives_kek_env() -> None:
    mounts, envs = _agent_docker_mounts_and_envs()
    assert mounts, "expected agent docker_command to declare its mounts"

    for mount in mounts:
        lower = mount.lower()
        assert "kek" not in lower, f"agent mount references KEK: {mount}"
        assert "/run/secrets" not in lower, f"agent mounts /run/secrets: {mount}"
        assert "cinipal-pg" not in lower, f"agent must not mount Postgres volume: {mount}"

    for key in KEK_ENV_KEYS:
        assert key not in envs, f"agent container must not receive {key}"


def test_no_agent_compose_service_mounts_kek_or_shares_kek_volume() -> None:
    agent_mounts, _ = _agent_docker_mounts_and_envs()
    agent_volume_sources = {m.split(":", 1)[0] for m in agent_mounts}

    kek_holding_services: list[str] = []
    for path, data in _load_compose_files():
        services = data.get("services") or {}
        for svc_name, svc in services.items():
            if not isinstance(svc, dict):
                continue
            volumes = [str(v) for v in (svc.get("volumes") or [])]
            env_raw = svc.get("environment") or {}
            env_keys = list(env_raw.keys()) if isinstance(env_raw, dict) else [str(e).split("=", 1)[0] for e in env_raw]

            mounts_kek = any(
                "kek" in v.lower() or KEK_CONTAINER_PATH in v
                for v in volumes
            )
            has_kek_env = any(k in KEK_ENV_KEYS for k in env_keys)

            if "agent" in svc_name.lower():
                assert not mounts_kek, f"agent service {svc_name} in {path} mounts KEK"
                assert not has_kek_env, f"agent service {svc_name} in {path} sets KEK env"

            if mounts_kek or has_kek_env:
                kek_holding_services.append(f"{path.relative_to(ROOT)}:{svc_name}")
                # KEK must be mounted read-only directly from host file, never on a volume an agent mounts.
                for vol in volumes:
                    if "kek" in vol.lower() or KEK_CONTAINER_PATH in vol:
                        src = vol.split(":", 1)[0]
                        assert src not in agent_volume_sources, (
                            f"KEK mount source {src!r} in {svc_name} is also mounted by agent containers"
                        )
                        assert vol.endswith(":ro"), f"KEK mount in {svc_name} must be read-only: {vol}"

    # Only the control plane, the action executor's service and the tool server (M02-14) mount the KEK.
    assert sorted(kek_holding_services) == [
        "connector/compose.yml:connector", "control/compose.yml:web", "tools/compose.yml:tools",
    ]


def test_deploy_doc_documents_host_disk_encryption_and_check_script() -> None:
    doc = (ROOT / "docs/deploy.md").read_text(encoding="utf-8")
    assert "Encryption at rest (AES-256)" in doc
    assert "cryptsetup luksFormat" in doc
    assert "scripts/encryption_check.py" in doc
    assert "CINIPAL_KEK_FILE" in doc
    assert "CINIPAL_KMS_KEY_ID" in doc
    assert (ROOT / "scripts/encryption_check.py").is_file()
