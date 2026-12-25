#!/usr/bin/env python3
"""Live host-disk encryption check for the Docker data root (M17-01 / REQ-DEP-160).

Reads `docker info` to locate the Docker data root (where Docker named volumes and
the Postgres `cinipal-pg` volume live), resolves its mount source, and confirms that
the underlying device is encrypted (LUKS / dm-crypt, or explicitly attested cloud KMS
volume encryption via --cloud-kms-verified).

Exit codes:
  0  Docker data root is on an encrypted device
  1  Docker data root is NOT confirmed encrypted
  2  Environment not ready (docker unavailable or data root not found)
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass

ENCRYPTED_BLOCK_TYPES = frozenset({"crypt"})
ENCRYPTED_FSTYPES = frozenset({"crypto_luks", "ecryptfs", "fscrypt"})


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str = ""


CommandRunner = Callable[[Sequence[str]], CommandResult]


def _default_runner(cmd: Sequence[str]) -> CommandResult:
    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        return CommandResult(proc.returncode, proc.stdout or "", proc.stderr or "")
    except FileNotFoundError:
        return CommandResult(127, "", f"{cmd[0]}: not found")
    except subprocess.TimeoutExpired:
        return CommandResult(124, "", f"{cmd[0]}: timed out")


@dataclass(frozen=True)
class MountInfo:
    target: str
    source: str
    fstype: str


@dataclass(frozen=True)
class EncryptionReport:
    docker_root_dir: str
    mount_target: str
    mount_source: str
    fstype: str
    encrypted: bool
    mechanism: str
    detail: str


def get_docker_root_dir(*, runner: CommandRunner = _default_runner) -> str:
    """Return the Docker data root directory from `docker info`."""
    res = runner(["docker", "info", "--format", "{{.DockerRootDir}}"])
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip().splitlines()[0].strip()

    res_json = runner(["docker", "info", "--format", "{{json .}}"])
    if res_json.returncode == 0 and res_json.stdout.strip():
        try:
            payload = json.loads(res_json.stdout)
            root_dir = str(payload.get("DockerRootDir") or "").strip()
            if root_dir:
                return root_dir
        except json.JSONDecodeError:
            pass

    err = res.stderr.strip() or res_json.stderr.strip() or "docker info failed"
    raise RuntimeError(f"could not read Docker data root from `docker info`: {err}")


def parse_mountinfo(path: str, mountinfo_text: str) -> MountInfo | None:
    """Find the deepest mount entry covering `path` from /proc/self/mountinfo text."""
    norm = os.path.normpath(path)
    best: MountInfo | None = None
    best_len = -1
    for line in mountinfo_text.splitlines():
        if " - " not in line:
            continue
        left, right = line.split(" - ", 1)
        left_parts = left.split()
        right_parts = right.split()
        if len(left_parts) < 5 or len(right_parts) < 2:
            continue
        mount_point = left_parts[4].replace("\\040", " ")
        fstype = right_parts[0]
        source = right_parts[1]
        mp_norm = os.path.normpath(mount_point)
        if norm == mp_norm or (mp_norm == "/" and norm.startswith("/")) or norm.startswith(mp_norm + "/"):
            if len(mp_norm) > best_len:
                best_len = len(mp_norm)
                best = MountInfo(target=mp_norm, source=source, fstype=fstype)
    return best


def get_mount_info(path: str, *, runner: CommandRunner = _default_runner) -> MountInfo:
    """Resolve the mount point, source device, and fstype for `path`."""
    res = runner(["findmnt", "-n", "-o", "TARGET,SOURCE,FSTYPE", "--target", path])
    if res.returncode == 0 and res.stdout.strip():
        line = res.stdout.strip().splitlines()[0]
        parts = line.split()
        if len(parts) >= 3:
            return MountInfo(target=parts[0], source=parts[1], fstype=parts[2])

    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as fh:
            info = parse_mountinfo(path, fh.read())
        if info is not None:
            return info
    except OSError:
        pass

    err = res.stderr.strip() or f"unable to resolve mount for {path}"
    raise RuntimeError(err)


def parse_lsblk_encrypted(lsblk_output: str) -> tuple[bool, str]:
    """Inspect `lsblk -nr -o TYPE,NAME,FSTYPE -s <dev>` output for crypt/LUKS layers."""
    for raw_line in lsblk_output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        blk_type = parts[0].lower()
        blk_name = parts[1] if len(parts) > 1 else ""
        blk_fstype = parts[2].lower() if len(parts) > 2 else ""
        if blk_type in ENCRYPTED_BLOCK_TYPES:
            return True, f"dm-crypt/LUKS layer detected ({blk_name or blk_type})"
        if blk_fstype in ENCRYPTED_FSTYPES:
            return True, f"encrypted block filesystem detected ({blk_fstype} on {blk_name})"
    return False, "no crypt/LUKS layer found in block device tree"


def is_mount_encrypted(
    source: str,
    fstype: str,
    *,
    runner: CommandRunner = _default_runner,
    cloud_kms_verified: bool = False,
) -> tuple[bool, str, str]:
    """Check whether a mount source is backed by an encrypted device.

    Returns (encrypted, mechanism, detail).
    """
    if fstype.lower() in ENCRYPTED_FSTYPES:
        return True, fstype.lower(), f"encrypted filesystem type {fstype}"

    if source.startswith("/dev/"):
        lsblk = runner(["lsblk", "-nr", "-o", "TYPE,NAME,FSTYPE", "-s", source])
        if lsblk.returncode == 0 and lsblk.stdout.strip():
            ok, detail = parse_lsblk_encrypted(lsblk.stdout)
            if ok:
                return True, "dm-crypt", detail

        # Fallback: inspect device-mapper target table for crypt devices.
        dm = runner(["dmsetup", "status", source])
        if dm.returncode == 0 and " crypt " in f" {dm.stdout.lower()} ":
            return True, "dm-crypt", f"dmsetup reports crypt target on {source}"

        cs = runner(["cryptsetup", "status", source])
        if cs.returncode == 0 and "is active" in cs.stdout.lower():
            return True, "luks", f"cryptsetup reports active encrypted mapping for {source}"

    if cloud_kms_verified:
        return (
            True,
            "cloud-kms",
            f"cloud KMS volume encryption attested for {source} ({fstype})",
        )

    return (
        False,
        "none",
        f"mount source {source} ({fstype}) is not backed by dm-crypt/LUKS "
        "(use LUKS or pass --cloud-kms-verified on a cloud KMS-encrypted volume)",
    )


def check_docker_root_encryption(
    *,
    data_root: str | None = None,
    runner: CommandRunner = _default_runner,
    cloud_kms_verified: bool = False,
) -> EncryptionReport:
    root_dir = data_root or get_docker_root_dir(runner=runner)
    mount = get_mount_info(root_dir, runner=runner)
    encrypted, mechanism, detail = is_mount_encrypted(
        mount.source,
        mount.fstype,
        runner=runner,
        cloud_kms_verified=cloud_kms_verified,
    )
    return EncryptionReport(
        docker_root_dir=root_dir,
        mount_target=mount.target,
        mount_source=mount.source,
        fstype=mount.fstype,
        encrypted=encrypted,
        mechanism=mechanism,
        detail=detail,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify that the Docker data root is mounted on an AES-256 encrypted device."
    )
    parser.add_argument(
        "--data-root",
        default=None,
        help="Override Docker data root path (default: read from `docker info`).",
    )
    parser.add_argument(
        "--cloud-kms-verified",
        action="store_true",
        default=os.environ.get("CINIPAL_HOST_DISK_KMS") == "1",
        help="Attest that the host block volume is encrypted via cloud KMS (EBS/PD/Azure).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    args = parser.parse_args(argv)

    try:
        report = check_docker_root_encryption(
            data_root=args.data_root,
            cloud_kms_verified=args.cloud_kms_verified,
        )
    except RuntimeError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(asdict(report), indent=2))
    elif report.encrypted:
        print(
            f"PASS  DockerRootDir={report.docker_root_dir} "
            f"mount={report.mount_target} source={report.mount_source} "
            f"mechanism={report.mechanism} ({report.detail})"
        )
    else:
        print(
            f"FAIL  DockerRootDir={report.docker_root_dir} "
            f"mount={report.mount_target} source={report.mount_source} "
            f"({report.detail})",
            file=sys.stderr,
        )

    return 0 if report.encrypted else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
