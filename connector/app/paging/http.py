"""Injectable HTTP client for paging adapters. Tests pass a fake; production uses urllib."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Mapping, Protocol


class HttpClient(Protocol):
    def request(
        self,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> tuple[int, Any]:
        """Return `(status, parsed JSON or {})`."""


class UrllibHttpClient:
    """Small urllib client. No redirects; JSON in and out."""

    def __init__(self, base_url: str, *, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(
        self,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str] | None = None,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> tuple[int, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}" if path else self.base_url
        if params:
            url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
        body = None if json_body is None else json.dumps(json_body).encode("utf-8")
        req_headers = {"Accept": "application/json", **dict(headers or {})}
        if body is not None:
            req_headers.setdefault("Content-Type", "application/json")
        request = urllib.request.Request(url, data=body, headers=req_headers, method=method.upper())
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                raw = resp.read()
                return int(resp.status), _parse_json(raw)
        except urllib.error.HTTPError as exc:
            return int(exc.code), _parse_json(exc.read())


def _parse_json(raw: bytes) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
