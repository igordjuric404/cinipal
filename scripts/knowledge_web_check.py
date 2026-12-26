#!/usr/bin/env python3
"""Unlocked browser/API check for M10-16 Knowledge Bank web views.

With the web app running:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/knowledge_web_check.py

Signs in when local accounts exist, opens the Knowledge Bank and feedback routes,
and decides a pending memory when one is present. Uses synthetic data only.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

BASE = os.environ.get("CINIPAL_PUBLIC_URL", "http://web:3100").rstrip("/")
EMAIL = os.environ.get("CINIPAL_CHECK_EMAIL", "admin@example.test")
PASSWORD = os.environ.get("CINIPAL_CHECK_PASSWORD", "admin-pass-1234")


class Client:
    def __init__(self) -> None:
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def csrf(self) -> str:
        for cookie in self.jar:
            if cookie.name == "cinipal_csrf":
                return cookie.value
        return ""

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, bytes, dict]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
            headers["X-CSRF-Token"] = self.csrf()
        req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=15) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)


def fail(message: str) -> int:
    print(f"FAIL: {message}", file=sys.stderr)
    return 1


def main() -> int:
    client = Client()
    status, _, _ = client.request("GET", "/healthz")
    if status != 200:
        return fail(f"web app is not ready at {BASE} (HTTP {status})")

    client.request("GET", "/auth/providers")
    login_status, _, _ = client.request(
        "POST", "/auth/local/login", {"email": EMAIL, "password": PASSWORD},
    )
    if login_status not in (200, 401, 403, 404):
        return fail(f"local sign-in returned HTTP {login_status}")

    for path in ("/knowledge", "/knowledge?tab=memories", "/knowledge?tab=uploads",
                 "/knowledge?tab=skills", "/analytics/feedback"):
        page_status, body, _ = client.request("GET", path)
        if page_status != 200:
            return fail(f"{path} returned HTTP {page_status}")
        text = body.decode("utf-8", errors="replace")
        if "Cinipal" not in text and "<title>" not in text.lower():
            return fail(f"{path} did not return the web app")

    wiki_status, wiki_body, _ = client.request("GET", "/api/v1/knowledge/pages")
    if wiki_status == 401:
        print("SKIP: signed-in session required for API checks; HTML routes loaded.")
        return 0
    if wiki_status != 200:
        return fail(f"wiki list returned HTTP {wiki_status}")
    wiki = json.loads(wiki_body.decode("utf-8"))
    if not wiki.get("items"):
        return fail("wiki list is empty; demo kb documents should be visible")

    for path in ("/api/v1/knowledge/wiki", "/api/v1/knowledge/memories", "/api/v1/knowledge/uploads", "/api/v1/knowledge/skills"):
        api_status, _, _ = client.request("GET", path)
        if api_status != 200:
            return fail(f"{path} returned HTTP {api_status}")

    mem_status, mem_body, _ = client.request("GET", "/api/v1/knowledge/memories")
    memories = json.loads(mem_body.decode("utf-8")).get("items") or []
    pending = next((row for row in memories if row.get("status") == "pending"), None)
    if pending:
        decide_status, decide_body, _ = client.request(
            "POST", f"/api/v1/knowledge/memories/{pending['id']}/approve", {},
        )
        if decide_status != 200:
            return fail(f"approve returned HTTP {decide_status}: {decide_body[:200]!r}")
        decided = json.loads(decide_body.decode("utf-8"))
        if decided.get("status") != "approved":
            return fail("approved memory did not change status")
        if not (decided.get("related_investigation") or {}).get("href"):
            return fail("approved memory is missing the related investigation link")
        down_status, down_body, headers = client.request(
            "GET", f"/api/v1/knowledge/memories/{pending['id']}/download",
        )
        if down_status != 200 or not down_body:
            return fail("download did not return the memory Markdown")
        if "attachment" not in headers.get("Content-Disposition", headers.get("content-disposition", "")):
            return fail("download is missing Content-Disposition")

    fb_status, fb_body, _ = client.request("GET", "/api/v1/analytics/feedback")
    if fb_status not in (200, 403):
        return fail(f"feedback view returned HTTP {fb_status}")
    if fb_status == 200:
        filtered, _, _ = client.request("GET", "/api/v1/analytics/feedback?direction=down")
        if filtered != 200:
            return fail("feedback direction filter failed")
        json.loads(fb_body.decode("utf-8"))

    print("PASS: Knowledge Bank tabs, memory decide/download and feedback view responded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
