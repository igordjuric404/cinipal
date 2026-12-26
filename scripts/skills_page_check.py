"""Live check of the Skills page API for M10-17 (not a locked test).

Create a skill through the same routes the editor uses, then read it back.
A signed-out save must be refused.

  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/skills_page_check.py

Needs the web app on CONTROL_URL (default http://web:3100). Sign in with
CINIPAL_CHECK_EMAIL and CINIPAL_CHECK_PASSWORD when local sign-in is on.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
import uuid

CONTROL = os.environ.get("CONTROL_URL", "http://web:3100").rstrip("/")
EMAIL = os.environ.get("CINIPAL_CHECK_EMAIL", "").strip()
PASSWORD = os.environ.get("CINIPAL_CHECK_PASSWORD", "").strip()
NAME = f"page-check-{uuid.uuid4().hex[:8]}"
SKILL_MD = (
    f"---\nname: {NAME}\ndescription: When the skills page check saves a skill.\n---\n\n"
    "1. Read the saved skill back.\n"
)


class Session:
    def __init__(self) -> None:
        self.cookies: dict[str, str] = {}

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
        data = None if body is None else json.dumps(body).encode()
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{key}={value}" for key, value in self.cookies.items())
        csrf = self.cookies.get("cinipal_csrf")
        if csrf and method != "GET":
            headers["X-CSRF-Token"] = csrf
        req = urllib.request.Request(CONTROL + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                self._store_cookies(response.headers)
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            self._store_cookies(exc.headers)
            raw = exc.read()
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = raw.decode("utf-8", "replace")
            return exc.code, parsed

    def _store_cookies(self, headers) -> None:
        for item in headers.get_all("Set-Cookie") or []:
            pair = item.split(";", 1)[0]
            if "=" in pair:
                key, value = pair.split("=", 1)
                self.cookies[key] = value


def expect(label: str, got, want) -> None:
    if got != want:
        raise AssertionError(f"{label}: got {got!r}, want {want!r}")
    print(f"OK {label}")


def main() -> int:
    session = Session()
    try:
        status, _ = session.request("GET", "/healthz")
    except OSError as exc:
        print(f"Environment not ready: {CONTROL}/healthz is not answering ({exc}).", file=sys.stderr)
        return 2
    expect("web app health", status, 200)

    signed_out = Session()
    signed_out.request("GET", "/auth/providers")
    status, body = signed_out.request(
        "POST", "/api/v1/knowledge/skills",
        {"name": NAME, "description": "When the skills page check saves a skill.", "body": "1. Read back.\n"},
    )
    expect("signed-out save refused", status, 401)

    page_status, page = session.request("GET", "/knowledge/skills")
    if page_status != 200:
        print(f"Environment not ready: GET /knowledge/skills returned {page_status}.", file=sys.stderr)
        return 2
    expect("skills page is served", page_status, 200)

    if not EMAIL or not PASSWORD:
        print("Skip signed-in create: set CINIPAL_CHECK_EMAIL and CINIPAL_CHECK_PASSWORD.")
        return 0

    session.request("GET", "/auth/providers")
    status, body = session.request("POST", "/auth/local/login", {"email": EMAIL, "password": PASSWORD})
    if status != 200:
        print(f"Environment not ready: local sign-in returned {status} {body}.", file=sys.stderr)
        return 2

    status, created = session.request("POST", "/api/v1/knowledge/skills", {"skill_md": SKILL_MD})
    expect("editor save", status, 201)
    expect("saved name", created.get("name"), NAME)

    status, read_back = session.request("GET", f"/api/v1/knowledge/skills/{NAME}")
    expect("read back status", status, 200)
    expect("read back name", read_back.get("name"), NAME)
    if "Read the saved skill back" not in (read_back.get("body") or ""):
        raise AssertionError("read back body missed the saved Markdown")
    print("OK read back body")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        raise SystemExit(1)
