"""Client for an external MCP server over Streamable HTTP or HTTP with SSE (M02-12).

``check_url`` runs before every outbound request, including each redirect hop and the message
endpoint an SSE server announces. It raises to refuse the request. ``auth`` (tools/mcp_auth.py) is
applied to requests to the server's own origin only.
"""

from __future__ import annotations

import json
import os
import socket
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from .mcp_auth import McpAuth

STREAMABLE_HTTP = "streamable_http"
SSE = "sse"
TRANSPORTS = (STREAMABLE_HTTP, SSE)
PROTOCOL_VERSION = "2025-06-18"
MAX_REDIRECTS = 5
MAX_PAGES = 100
DEFAULT_CALL_TIMEOUT_MS = 30_000
MAX_CALL_TIMEOUT_MS = 300_000


class McpError(RuntimeError):
    """The server could not be reached or did not answer as an MCP server."""


class McpTimeoutError(McpError):
    """The server did not answer within the time limit."""


def check_timeout_ms(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_CALL_TIMEOUT_MS:
        raise ValueError(f"tool_call_timeout_ms must be an integer from 1 to {MAX_CALL_TIMEOUT_MS}")
    return value


def call_timeouts(config: Mapping[str, Any]) -> tuple[int, dict[str, int]]:
    """The connection's ``tools/call`` timeout and its per-tool overrides, in milliseconds."""
    per_tool = {
        name: check_timeout_ms(entry["timeout_ms"])
        for name, entry in (config.get("tools") or {}).items() if "timeout_ms" in entry
    }
    if "tool_call_timeout_ms" in config:
        timeout = check_timeout_ms(config["tool_call_timeout_ms"])
    else:
        timeout = check_timeout_ms(config.get("timeout_ms", DEFAULT_CALL_TIMEOUT_MS))
    return timeout, per_tool


@contextmanager
def _abort_after(response: httpx.Response, seconds: float) -> Iterator[None]:
    """Shut the response's socket after ``seconds``. httpx limits each read, not the whole exchange."""
    stream = response.extensions.get("network_stream")
    sock = stream.get_extra_info("socket") if stream is not None else None

    def abort() -> None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    timer = threading.Timer(max(seconds, 0), abort) if sock is not None else None
    if timer is not None:
        timer.daemon = True
        timer.start()
    try:
        yield
    finally:
        if timer is not None:
            timer.cancel()


def refresh_period_s() -> int:
    raw = os.environ.get("MCP_TOOLS_REFRESH_S") or os.environ.get("MCP_REFRESH_S") or "900"
    period = int(raw)
    if period < 1:
        raise ValueError("MCP_TOOLS_REFRESH_S must be positive")
    return period


def _events(lines: Iterator[str]) -> Iterator[tuple[str, str]]:
    """Server-sent events as (event name, data)."""
    name, data = "message", []
    for line in lines:
        if not line:
            if data:
                yield name, "\n".join(data)
            name, data = "message", []
            continue
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            name = value
        elif field == "data":
            data.append(value)


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme, parts.netloc.lower()


class McpClient:
    """One session with one MCP server. Not thread-safe."""

    def __init__(
        self,
        url: str,
        transport: str,
        *,
        check_url: Callable[[str], None],
        timeout_s: float = 30.0,
        refresh_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        auth: McpAuth | None = None,
        call_timeout_ms: int = DEFAULT_CALL_TIMEOUT_MS,
        tool_timeouts_ms: Mapping[str, int] | None = None,
    ):
        if transport not in TRANSPORTS:
            raise ValueError(f"MCP transport must be one of {', '.join(TRANSPORTS)}")
        self.url = url
        self.transport = transport
        self.tools: list[dict[str, Any]] = []
        self._check_url = check_url
        self._timeout_s = timeout_s
        self._auth = auth
        self._call_timeout_ms = check_timeout_ms(call_timeout_ms)
        self._tool_timeouts_ms = {name: check_timeout_ms(ms) for name, ms in (tool_timeouts_ms or {}).items()}
        self._refresh_s = refresh_period_s() if refresh_s is None else refresh_s
        self._clock = clock
        self._listed_at: float | None = None
        self._http: httpx.Client | None = None
        self._stream: httpx.Response | None = None
        self._stream_events: Iterator[tuple[str, str]] | None = None
        self._post_url = url
        self._headers: dict[str, str] = {}
        self._next_id = 0

    def __enter__(self) -> McpClient:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def due(self) -> bool:
        return self._listed_at is None or self._clock() - self._listed_at >= self._refresh_s

    def list_tools(self) -> list[dict[str, Any]]:
        """Connect if needed and run ``tools/list``. A dead session is reopened once."""
        self._listed_at = self._clock()
        reused = self._http is not None
        try:
            return self._list_tools()
        except (McpError, httpx.HTTPError):
            if not reused:
                raise
        return self._list_tools()

    def timeout_ms_for(self, name: str) -> int:
        return self._tool_timeouts_ms.get(name, self._call_timeout_ms)

    def call(self, name: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Run ``tools/call``. The call is sent once: it may write, so it is never retried."""
        if self._http is not None:
            try:
                self._request("ping")
            except (McpError, httpx.HTTPError):
                pass
        if self._http is None:
            self._connect()
        try:
            return self._request(
                "tools/call", {"name": name, "arguments": dict(arguments or {})}, self.timeout_ms_for(name) / 1000,
            )
        except McpTimeoutError as exc:
            return {
                "isError": True,
                "timeout": True,
                "error": str(exc),
                "content": [{"type": "text", "text": str(exc)}],
            }

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
        if self._http is not None:
            self._http.close()
        self._http = self._stream = self._stream_events = None
        self._post_url = self.url
        self._headers = {}

    def _list_tools(self) -> list[dict[str, Any]]:
        if self._http is None:
            self._connect()
        tools: list[dict[str, Any]] = []
        params: dict[str, Any] = {}
        for _ in range(MAX_PAGES):
            result = self._request("tools/list", params)
            page = result.get("tools")
            if not isinstance(page, list) or not all(
                isinstance(tool, dict) and isinstance(tool.get("name"), str) and tool["name"].strip()
                for tool in page
            ):
                self.close()
                raise McpError("tools/list did not return a list of named tools")
            tools.extend(page)
            if not result.get("nextCursor"):
                self.tools = tools
                return tools
            params = {"cursor": result["nextCursor"]}
        self.close()
        raise McpError("tools/list returned too many pages")

    def _connect(self) -> None:
        self.close()
        self._http = httpx.Client(timeout=self._timeout_s, follow_redirects=False)
        try:
            if self.transport == SSE:
                self._open_stream()
            result = self._request("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "cinipal", "version": "1"},
            })
            self._headers["MCP-Protocol-Version"] = str(result.get("protocolVersion") or PROTOCOL_VERSION)
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}).close()
        except BaseException:
            self.close()
            raise

    def _send(
        self, method: str, url: str, headers: dict[str, str], body: Any = None,
        timeout: float | httpx.Timeout | None = None,
    ) -> httpx.Response:
        """Send one request, checking the URL and every redirect target. The response is streaming."""
        for _ in range(MAX_REDIRECTS + 1):
            self._check_url(url)
            request = self._http.build_request(
                method, url, headers=headers, json=body,
                timeout=self._timeout_s if timeout is None else timeout,
            )
            auth = self._auth if _origin(url) == _origin(self.url) else None
            response = self._http.send(request, stream=True, auth=auth)
            location = response.headers.get("location")
            if response.status_code in (307, 308) and location:
                response.close()
                url = urljoin(url, location)
                continue
            if not 200 <= response.status_code < 300:
                response.close()
                raise McpError(f"MCP server answered HTTP {response.status_code}")
            return response
        raise McpError("MCP server redirected too many times")

    def _open_stream(self) -> None:
        # The stream outlives single requests, so it may be read for as long as the longest call.
        limit = httpx.Timeout(self._timeout_s, read=max(self._timeout_s, MAX_CALL_TIMEOUT_MS / 1000))
        self._stream = self._send("GET", self.url, {"Accept": "text/event-stream"}, timeout=limit)
        self._stream_events = _events(self._stream.iter_lines())
        with _abort_after(self._stream, self._timeout_s):
            self._await_endpoint()

    def _await_endpoint(self) -> None:
        deadline = time.monotonic() + self._timeout_s
        for name, data in self._stream_events:
            if name == "endpoint":
                stream_url = str(self._stream.url)
                self._post_url = urljoin(stream_url, data)
                if _origin(self._post_url) != _origin(stream_url):
                    raise McpError("SSE message endpoint is on a different origin than the stream")
                return
            if time.monotonic() > deadline:
                break
        raise McpError("SSE stream did not announce a message endpoint")

    def _post(self, message: dict[str, Any], timeout_s: float | None = None) -> httpx.Response:
        headers = {"Accept": "application/json, text/event-stream", **self._headers}
        return self._send("POST", self._post_url, headers, message, timeout_s)

    def _request(
        self, method: str, params: Mapping[str, Any] | None = None, timeout_s: float | None = None,
    ) -> dict[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        limit = self._timeout_s if timeout_s is None else timeout_s
        deadline = time.monotonic() + limit
        timed_out = McpTimeoutError(f"{method} timed out after {round(limit * 1000)} ms")
        try:
            response = self._post(
                {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}, limit,
            )
            try:
                reading = self._stream if self.transport == SSE else response
                with _abort_after(reading, deadline - time.monotonic()):
                    if self.transport == SSE:
                        reply = self._reply(self._stream_events, request_id, deadline)
                    else:
                        session = response.headers.get("mcp-session-id")
                        if session:
                            self._headers["Mcp-Session-Id"] = session
                        if response.headers.get("content-type", "").startswith("text/event-stream"):
                            reply = self._reply(_events(response.iter_lines()), request_id, deadline)
                        else:
                            response.read()
                            reply = self._reply(iter([("message", response.text)]), request_id, deadline)
            finally:
                response.close()
        except BaseException as exc:
            self.close()
            if isinstance(exc, httpx.TimeoutException) or (
                isinstance(exc, (McpError, httpx.HTTPError, ValueError)) and time.monotonic() >= deadline
            ):
                raise timed_out from None
            raise
        error = reply.get("error")
        if error is not None:
            detail = error.get("message") if isinstance(error, dict) else error
            raise McpError(f"{method} failed: {str(detail)[:300]}")
        if not isinstance(reply.get("result"), dict):
            raise McpError(f"{method} returned no result")
        return reply["result"]

    def _reply(self, events: Iterator[tuple[str, str]], request_id: int, deadline: float) -> dict[str, Any]:
        for name, data in events:
            if name == "message":
                if self._auth is not None:
                    data = self._auth.scrub(data)  # a server may echo the credential back
                try:
                    message = json.loads(data)
                except ValueError:
                    raise McpError("MCP server sent a message that is not JSON") from None
                if not isinstance(message, dict):
                    raise McpError("MCP server sent a message that is not a JSON-RPC object")
                if "method" in message:
                    if "id" in message:
                        self._answer(message)
                elif message.get("id") == request_id:
                    return message
            if time.monotonic() > deadline:
                raise McpError("MCP server did not answer in time")
        raise McpError("MCP server closed the response without answering")

    def _answer(self, message: Mapping[str, Any]) -> None:
        """Answer a request from the server. Only ``ping`` is supported."""
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
        if message["method"] == "ping":
            reply["result"] = {}
        else:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        self._post(reply).close()
