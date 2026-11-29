"""Prometheus HTTP API (read only)."""
import httpx

from .config import env


def _url() -> str:
    return (env("PROM_URL") or "http://lgtm:9090").rstrip("/")


def _result(resp: httpx.Response) -> list[dict]:
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != "success":
        raise RuntimeError(f"Prometheus error: {body.get('error')}")
    return body.get("data", {}).get("result", [])


def query(expr: str) -> list[dict]:
    """Instant query. Each item: {"metric": {...}, "value": [ts, "value"]}."""
    return _result(httpx.get(_url() + "/api/v1/query", params={"query": expr}, timeout=15))


def query_range(expr: str, start: float, end: float, step: str = "5s") -> list[dict]:
    """Range query. Each item: {"metric": {...}, "values": [[ts, "value"], ...]}."""
    params = {"query": expr, "start": f"{start:.3f}", "end": f"{end:.3f}", "step": step}
    return _result(httpx.get(_url() + "/api/v1/query_range", params=params, timeout=20))
