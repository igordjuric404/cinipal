#!/usr/bin/env python3
"""Live container hardening check (M17-04 / REQ-INT-021).

Inspects running Cinipal Docker containers via `docker inspect` and verifies:
- non-root user 1000:1000 (except documented exceptions: connector, postgres, lgtm)
- CapDrop includes ALL
- SecurityOpt includes no-new-privileges
- ReadonlyRootfs enabled on first-party services
"""

from __future__ import annotations

import json
import subprocess
import sys

# Services expected to be hardened with UID/GID 1000, CapDrop ALL, no-new-privileges, and read-only rootfs.
STRICT_SERVICES = ("orders-sync", "standin", "web")
# Documented exceptions in docs/deploy.md (still require CapDrop ALL + no-new-privileges).
EXCEPTION_SERVICES = ("connector", "postgres")


def inspect_service(project: str, service: str) -> dict | None:
    res = subprocess.run(
        ["docker", "compose", "-p", project, "ps", "-q", service],
        capture_output=True,
        text=True,
        check=False,
    )
    cid = res.stdout.strip().splitlines()[0] if res.stdout.strip() else ""
    if not cid:
        return None
    insp = subprocess.run(
        ["docker", "inspect", cid],
        capture_output=True,
        text=True,
        check=False,
    )
    if insp.returncode != 0 or not insp.stdout.strip():
        return None
    data = json.loads(insp.stdout)
    return data[0] if data else None


def check_container(service: str, info: dict, *, require_uid_1000: bool) -> list[str]:
    errors: list[str] = []
    user = str(info.get("Config", {}).get("User") or "")
    host = info.get("HostConfig", {}) or {}
    cap_drop = [str(c).upper() for c in (host.get("CapDrop") or [])]
    sec_opt = [str(s) for s in (host.get("SecurityOpt") or [])]
    read_only = bool(host.get("ReadonlyRootfs", False))

    if require_uid_1000 and user not in ("1000", "1000:1000"):
        errors.append(f"{service}: expected User 1000:1000, got {user!r}")
    if "ALL" not in cap_drop:
        errors.append(f"{service}: CapDrop missing ALL (got {cap_drop!r})")
    if not any("no-new-privileges" in opt for opt in sec_opt):
        errors.append(f"{service}: SecurityOpt missing no-new-privileges (got {sec_opt!r})")
    if require_uid_1000 and not read_only:
        errors.append(f"{service}: ReadonlyRootfs is False")
    return errors


def main(argv: list[str] | None = None) -> int:
    project = argv[0] if argv else "cinipal"
    failures: list[str] = []
    checked = 0

    for svc in STRICT_SERVICES:
        info = inspect_service(project, svc)
        if info is None:
            print(f"SKIP  {svc}: container not running")
            continue
        checked += 1
        errs = check_container(svc, info, require_uid_1000=True)
        if errs:
            failures.extend(errs)
        else:
            print(f"PASS  {svc}: user=1000:1000 cap_drop=[ALL] no-new-privileges read_only=true")

    for svc in EXCEPTION_SERVICES:
        info = inspect_service(project, svc)
        if info is None:
            print(f"SKIP  {svc}: container not running")
            continue
        checked += 1
        errs = check_container(svc, info, require_uid_1000=False)
        if errs:
            failures.extend(errs)
        else:
            print(f"PASS  {svc}: cap_drop=[ALL] no-new-privileges (documented user exception)")

    if checked == 0:
        print("No running Cinipal containers found to inspect.", file=sys.stderr)
        return 2
    if failures:
        for msg in failures:
            print(f"FAIL  {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
