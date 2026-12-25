#!/usr/bin/env python3
"""Live TLS 1.2+ edge verification check using openssl s_client (M17-02, REQ-DEP-161).

Run on a host with the edge proxy listening:
    python3 scripts/tls_check.py --host 127.0.0.1 --port 443
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys


def probe_tls(host: str, port: int, flag: str, *, servername: str | None = None) -> tuple[bool, str]:
    """Run openssl s_client with a specific protocol flag. Returns (connected, detail)."""
    if not shutil.which("openssl"):
        return False, "openssl binary not found on PATH"
    cmd = [
        "openssl",
        "s_client",
        "-connect",
        f"{host}:{port}",
        flag,
    ]
    if servername:
        cmd.extend(["-servername", servername])
    proc = subprocess.run(
        cmd,
        input="",
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    connected = proc.returncode == 0 and "BEGIN CERTIFICATE" in output
    return connected, output.strip().splitlines()[-1] if output.strip() else f"exit {proc.returncode}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Cinipal edge proxy enforces TLS 1.2+")
    parser.add_argument("--host", default="127.0.0.1", help="Edge proxy host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=443, help="Edge proxy port (default: 443)")
    parser.add_argument("--servername", default=None, help="Optional SNI hostname")
    args = parser.parse_args(argv)

    failures: list[str] = []

    for legacy_flag, label in (("-tls1", "TLS 1.0"), ("-tls1_1", "TLS 1.1")):
        ok, detail = probe_tls(args.host, args.port, legacy_flag, servername=args.servername)
        if ok:
            failures.append(f"FAIL: {label} ({legacy_flag}) was accepted (must be refused)")
        else:
            print(f"PASS: {label} ({legacy_flag}) refused ({detail})")

    ok_12, detail_12 = probe_tls(args.host, args.port, "-tls1_2", servername=args.servername)
    if ok_12:
        print(f"PASS: TLS 1.2 (-tls1_2) accepted ({detail_12})")
    else:
        failures.append(f"FAIL: TLS 1.2 (-tls1_2) was not accepted ({detail_12})")

    if failures:
        for line in failures:
            print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
