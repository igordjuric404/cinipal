"""Compose and runtime mount tests ensuring no agent container mounts the KEK (M17-01, REQ-DEP-160)."""

from __future__ import annotations

from pathlib import Path

import yaml

from connector.app.agent import docker_command

REPO_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_KEK_TOKENS = ("kek", "cinipal_kek_file", "cinipal_kms_key_id", "master.key")


def _all_compose_files() -> list[Path]:
    files = list(REPO_ROOT.glob("**/compose*.yml"))
    root_compose = REPO_ROOT / "docker-compose.yml"
    if root_compose.is_file():
        files.append(root_compose)
    return sorted(set(files))


def test_no_agent_compose_service_mounts_or_receives_kek():
    for path in _all_compose_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        services = doc.get("services") or {}
        for svc_name, svc in services.items():
            if "agent" not in svc_name.lower():
                continue
            volumes = [str(v).lower() for v in (svc.get("volumes") or [])]
            env_raw = svc.get("environment") or []
            env_items = (
                [f"{k}={v}".lower() for k, v in env_raw.items()]
                if isinstance(env_raw, dict)
                else [str(e).lower() for e in env_raw]
            )
            for item in volumes + env_items:
                for tok in FORBIDDEN_KEK_TOKENS:
                    assert tok not in item, f"agent service {svc_name} in {path} exposes KEK token '{tok}': {item}"


def test_agent_docker_command_never_mounts_kek_path_or_env(monkeypatch):
    monkeypatch.setenv("CINIPAL_KEK_FILE", "/data/kek/master.key")
    monkeypatch.setenv("CINIPAL_KMS_KEY_ID", "arn:aws:kms:us-east-1:111122223333:key/test")
    cmd = docker_command("C-INC-1", "investigate", "cinipal-agent-C-INC-1-investigate-1")
    joined = " ".join(cmd).lower()
    for tok in FORBIDDEN_KEK_TOKENS:
        assert tok not in joined, f"agent docker_command leaked KEK token '{tok}': {cmd}"
