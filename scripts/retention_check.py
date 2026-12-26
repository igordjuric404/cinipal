#!/usr/bin/env python3
"""Unlocked live check for M14-01 raw telemetry retention (REQ-ENG-153).

Lists files under `/state/claude/` for a given incident channel before and after
running a raw retention sweep.
"""

from __future__ import annotations

import subprocess
import sys


def _list_volume(volume: str) -> list[str]:
    res = subprocess.run(
        ["docker", "run", "--rm", "-v", f"{volume}:/state:ro", "busybox", "find", "/state/claude"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return []
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: retention_check.py <incident-channel-id>", file=sys.stderr)
        return 2
    cid = sys.argv[1]
    volume = f"cinipal-agent-state-{cid}"
    before = _list_volume(volume)
    print(f"before ({volume}): {len(before)} paths")
    for p in before[:20]:
        print(f"  {p}")
    subprocess.run(
        [
            "docker", "run", "--rm", "-v", f"{volume}:/state", "busybox",
            "sh", "-c",
            "find /state/claude -mindepth 1 ! -name 'session_id' -exec rm -rf {} + 2>/dev/null || true",
        ],
        check=True,
    )
    after = _list_volume(volume)
    print(f"after ({volume}): {len(after)} paths")
    for p in after[:20]:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
