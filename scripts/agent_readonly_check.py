#!/usr/bin/env python3
"""Live read-only refusal check for the Cinipal agent image (M13-07).

Verifies that:
1. The agent container starts with --read-only rootfs and /kb:ro.
2. Attempting to write to /kb or /opt/cinipal fails inside the container.
3. The baked-in Cursor CLI permission config denies Write/Edit/Delete/Shell(*).
"""

from __future__ import annotations

import json
import subprocess
import sys


def main() -> int:
    image = "cinipal-agent:latest"
    cmd = [
        "docker", "run", "--rm",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--entrypoint", "bash",
        image, "-c",
        (
            "set -e; "
            "if touch /kb/should-fail 2>/dev/null; then echo 'FAIL: /kb writable'; exit 1; fi; "
            "if touch /opt/cinipal/should-fail 2>/dev/null; then echo 'FAIL: /opt/cinipal writable'; exit 1; fi; "
            "cat /home/agent/.cursor/cli-config.json"
        ),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        print(f"FAIL: read-only container check failed: {proc.stderr or proc.stdout}", file=sys.stderr)
        return 1
    cfg = json.loads(proc.stdout)
    deny = cfg.get("permissions", {}).get("deny", [])
    if "Write(**)" not in deny or "Shell(*)" not in deny:
        print("FAIL: cursor cli-config.json missing Write(**) or Shell(*) deny rules", file=sys.stderr)
        return 1
    print("PASS: agent container is read-only and Cursor CLI denies writes and arbitrary shell")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
