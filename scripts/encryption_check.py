#!/usr/bin/env python3
"""Live encryption-at-rest check for the Docker data root (M17-01 / REQ-DEP-160).

Run on the Linux host that runs Docker:

    python3 scripts/encryption_check.py

The check reads `docker info`, finds the mount that contains Docker's data root, and
passes when the backing block-device chain contains a dm-crypt/LUKS layer. Cloud
volume encryption is transparent to the guest; for that deployment pattern, verify the
control-plane setting and pass `--cloud-encrypted <attestation>` (for example
`--cloud-encrypted aws-ebs-default`).

Exit codes: 0 encrypted, 1 not encrypted or unknown, 2 required host tools are missing.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys


def run(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)


def docker_root_dir() -> str:
    if not shutil.which("docker"):
        raise RuntimeError("docker command not found")
    proc = run(["docker", "info", "--format", "{{json .}}"])
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "docker info failed").strip())
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("docker info did not return JSON") from exc
    root = str(info.get("DockerRootDir") or "").strip()
    if not root:
        raise RuntimeError("docker info did not report DockerRootDir")
    return root


def mount_source(path: str) -> tuple[str, str]:
    """Return (source, fstype) of the mount containing path."""
    if not shutil.which("findmnt"):
        raise RuntimeError("findmnt command not found (install util-linux)")
    proc = run(["findmnt", "-T", path, "-no", "SOURCE,FSTYPE"])
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError((proc.stderr or f"findmnt could not find {path}").strip())
    parts = proc.stdout.strip().splitlines()[0].split()
    if len(parts) < 2:
        raise RuntimeError(f"could not parse findmnt output: {proc.stdout.strip()!r}")
    return parts[0], parts[1]


def block_chain(source: str) -> list[dict[str, str]]:
    """The inverse lsblk dependency chain for one block device."""
    if not source.startswith("/dev/") or not shutil.which("lsblk"):
        return []
    proc = run(["lsblk", "-s", "-o", "NAME,TYPE,FSTYPE", "--json", source])
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    rows: list[dict[str, str]] = []

    def walk(nodes):
        for node in nodes or []:
            rows.append({
                "name": str(node.get("name") or ""),
                "type": str(node.get("type") or ""),
                "fstype": str(node.get("fstype") or ""),
            })
            walk(node.get("children"))

    walk(data.get("blockdevices"))
    return rows


def is_luks_backed(source: str) -> tuple[bool, str]:
    chain = block_chain(source)
    if any(row["type"] == "crypt" or row["fstype"] == "crypto_LUKS" for row in chain):
        detail = " -> ".join(
            f"{row['name']}[{row['type'] or row['fstype'] or '?'}]" for row in chain
        )
        return True, detail or source
    if chain:
        detail = " -> ".join(
            f"{row['name']}[{row['type'] or row['fstype'] or '?'}]" for row in chain
        )
    else:
        detail = "no block-device chain available"
    return False, detail


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify the Docker data root is on encrypted storage")
    parser.add_argument(
        "--cloud-encrypted",
        metavar="ATTESTATION",
        help=(
            "operator-verified cloud volume encryption attestation (for example aws-ebs-default); "
            "transparent cloud encryption cannot be observed from inside the guest"
        ),
    )
    parser.add_argument("--docker-root", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    try:
        root = args.docker_root or docker_root_dir()
        source, fstype = mount_source(root)
    except RuntimeError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2

    print(f"docker root: {root}")
    print(f"mount source: {source} ({fstype})")

    encrypted, detail = is_luks_backed(source)
    if encrypted:
        print(f"PASS Docker data root is backed by dm-crypt/LUKS: {detail}")
        return 0

    if args.cloud_encrypted:
        print(
            "PASS cloud volume encryption attested by operator "
            f"({args.cloud_encrypted}); guest-visible chain: {detail}"
        )
        return 0

    print(
        "FAIL Docker data root is not visibly LUKS-encrypted. "
        "Use an encrypted VM disk or move DockerRootDir onto encrypted storage. "
        f"guest-visible chain: {detail}",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
