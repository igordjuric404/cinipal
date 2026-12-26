#!/usr/bin/env python3
"""Unlocked live check for M14-02 GitHub change history ingestion (REQ-ENG-157).

Runs against a test repository the owner supplies via CLI args. Never uses
customer repositories or writes back to GitHub.
"""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: github_check.py <owner> <repo>", file=sys.stderr)
        return 2
    token = os.environ.get("GITHUB_READ_TOKEN", "").strip()
    if not token:
        print("GITHUB_READ_TOKEN is not set", file=sys.stderr)
        return 2
    owner, repo = sys.argv[1], sys.argv[2]
    resp = httpx.get(
        f"https://api.github.com/repos/{owner}/{repo}/pulls",
        params={"state": "closed", "per_page": 5},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        timeout=15.0,
    )
    print(f"GET /repos/{owner}/{repo}/pulls -> {resp.status_code}")
    return 0 if resp.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
