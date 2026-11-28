"""Loki: find an exact log excerpt in a time window."""
import httpx


def _query_range_url(loki_url: str) -> str:
    if "/loki/api/v1" in loki_url:
        return loki_url.split("/loki/api/v1")[0] + "/loki/api/v1/query_range"
    return loki_url + "/loki/api/v1/query_range"


def logql_string(text: str) -> str:
    """Quote a string for a LogQL line filter."""
    if "`" not in text:
        return f"`{text}`"
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def find_excerpt(loki_url: str, excerpt: str, start_s: float, end_s: float) -> dict:
    """Search all services for lines that hold the excerpt. Return {found, lines, query}."""
    query = '{service_name=~".+"} |= ' + logql_string(excerpt)
    params = {
        "query": query,
        "start": str(int(start_s * 1e9)),
        "end": str(int(end_s * 1e9)),
        "limit": "20",
        "direction": "forward",
    }
    resp = httpx.get(_query_range_url(loki_url), params=params, timeout=20)
    resp.raise_for_status()
    lines = []
    for stream in resp.json().get("data", {}).get("result", []):
        for _ts, line in stream.get("values", []):
            lines.append(line)
    hits = [line for line in lines if excerpt in line]
    return {"found": bool(hits), "lines": hits[:3], "query": query}
