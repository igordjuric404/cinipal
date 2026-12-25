#!/usr/bin/env python3
"""Unlocked host check verifying Docker's data root sits on an encrypted device (M17-01, REQ-DEP-160).

Usage:
    python3 scripts/encryption_check.py
    python3 scripts/encryption_check.py --root /var/lib/docker
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def get_docker_root_dir() -> str:
    res = subprocess.run(
        ["docker", "info", "--format", "{{.DockerRootDir}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(f"docker info failed: {res.stderr.strip() or res.stdout.strip()}")
    return res.stdout.strip()


def find_mount_source(target_path: str, mounts_text: str | None = None) -> tuple[str, str, str]:
    """Return (mount_source, mount_point, fs_type) for the longest matching mount point."""
    raw = mounts_text if mounts_text is not None else Path("/proc/mounts").read_text(encoding="utf-8")
    norm_target = os.path.normpath(target_path)
    best: tuple[str, str, str] | None = None
    best_len = -1
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        source, mount_point, fs_type = parts[0], os.path.normpath(parts[1]), parts[2]
        if norm_target == mount_point or (
            mount_point == "/" or norm_target.startswith(mount_point + "/")
        ):
            if len(mount_point) > best_len:
                best = (source, mount_point, fs_type)
                best_len = len(mount_point)
    if best is None:
        raise RuntimeError(f"no mount point found for {target_path}")
    return best


def _lsblk_devices() -> list[dict[str, Any]]:
    res = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,PATH,TYPE,FSTYPE,PKNAME"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return []
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return []
    return list(data.get("blockdevices") or [])


def _flatten_devices(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for node in nodes:
        out.append(node)
        children = node.get("children")
        if isinstance(children, list):
            out.extend(_flatten_devices(children))
    return out


def is_device_encrypted(
    source: str,
    *,
    lsblk_devices: list[dict[str, Any]] | None = None,
    dm_uuid: str | None = None,
    cloud_encrypted_env: str | None = None,
) -> tuple[bool, str]:
    """Check whether `source` is backed by LUKS/dm-crypt or declared cloud KMS encryption."""
    lower = source.lower()
    if dm_uuid and "crypt-luks" in dm_uuid.lower():
        return True, f"dm-crypt LUKS ({dm_uuid.strip()})"

    devices = _flatten_devices(lsblk_devices if lsblk_devices is not None else _lsblk_devices())
    by_path = {str(d.get("path") or ""): d for d in devices if d.get("path")}
    by_name = {str(d.get("name") or ""): d for d in devices if d.get("name")}

    cur = by_path.get(source) or by_name.get(os.path.basename(source))
    seen: set[str] = set()
    while cur is not None:
        name = str(cur.get("name") or "")
        if name in seen:
            break
        seen.add(name)
        dev_type = str(cur.get("type") or "").lower()
        fs_type = str(cur.get("fstype") or "").lower()
        if dev_type == "crypt" or "luks" in fs_type or "crypt" in fs_type:
            return True, f"encrypted block device ({name}: type={dev_type}, fstype={fs_type})"
        pk = str(cur.get("pkname") or "")
        cur = by_name.get(pk) if pk else None

    if lower.startswith("/dev/mapper/") and dm_uuid is None:
        try:
            real = os.path.realpath(source)
            dm_name = os.path.basename(real)
            uuid_path = Path(f"/sys/block/{dm_name}/dm/uuid")
            if uuid_path.is_file():
                u = uuid_path.read_text(encoding="utf-8").strip()
                if "crypt-luks" in u.lower():
                    return True, f"dm-crypt LUKS ({u})"
        except OSError:
            pass

    flag = cloud_encrypted_env if cloud_encrypted_env is not None else os.environ.get("CINIPAL_CLOUD_VOLUME_ENCRYPTED", "")
    if flag.strip().lower() in {"1", "true", "yes"}:
        return True, "cloud KMS volume encryption attested via CINIPAL_CLOUD_VOLUME_ENCRYPTED=1"

    return False, f"unencrypted mount source ({source})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Docker data root is on an encrypted device (M17-01).")
    parser.add_argument("--root", default="", help="Override Docker data root path (default: docker info).")
    args = parser.parse_args(argv)

    try:
        root_dir = args.root or get_docker_root_dir()
        source, mount_point, fs_type = find_mount_source(root_dir)
        encrypted, reason = is_device_encrypted(source)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    status = "ENCRYPTED" if encrypted else "UNENCRYPTED"
    print(f"DockerRootDir={root_dir} mount={mount_point} source={source} fstype={fs_type} status={status} ({reason})")
    return 0 if encrypted else 1


if __name__ == "__main__":
    raise SystemExit(main())
