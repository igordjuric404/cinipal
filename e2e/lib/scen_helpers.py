"""Helpers for scenarios_check.py (feature C) and judge_check.py (feature D2).

Sources the code under test cannot fake come first: Slack read with the
stand-in's token, Grafana's own rule API, Loki, the demo app's audit list,
and the Docker daemon. The connector's /events is a second source only.
"""
import json
import re
import subprocess
import time

import httpx
from slack_sdk.errors import SlackApiError

from . import lock
from .config import env, service_urls
from .containers import channel_problems
from .scenarios import ACTIONS, ALERTS, COMPONENTS, action_forms, banned_hits
from .services import to_epoch
from .transcript import verified_sessions

URLS = service_urls()
PROJECT = env("COMPOSE_PROJECT_NAME", "cinipal")
RULES_PATH = "/api/prometheus/grafana/api/v1/rules"
RULER_PATH = "/api/ruler/grafana/api/v1/rules"

# Every service URL these tests read. Each must be unset or equal its default,
# so the tests cannot be pointed at a fake service.
URL_DEFAULTS = {
    "ORDERS_SYNC_URL": "http://orders-sync:8080",
    "STANDIN_URL": "http://standin:8090",
    "CONNECTOR_URL": "http://connector:8070",
    "GRAFANA_URL": "http://lgtm:3000",
    "LOKI_URL": "http://lgtm:3100",
    "PROM_URL": "http://lgtm:9090",
    "OTLP_HTTP_URL": "http://lgtm:4318",
}


def lock_env_with_urls() -> None:
    """Add the URL rules to the lock's env check. Call it right before check_lock()."""
    lock.ENV_DEFAULTS.update(URL_DEFAULTS)


# ---------------------------------------------------------------- the demo app (orders-sync)

def demo_post(path: str, body: dict | None = None, headers: dict | None = None, timeout: float = 20) -> httpx.Response:
    return httpx.post(URLS["orders_sync"] + path, json=body if body is not None else {}, headers=headers or {},
                      timeout=timeout)


def reset() -> int:
    return httpx.post(URLS["orders_sync"] + "/admin/reset", timeout=20).status_code


def start_fault(kind: str, params: dict) -> httpx.Response:
    return demo_post(f"/admin/fault/{kind}", params)


def call_fix(path: str, body: dict, approved_by: str, proposal_id: str) -> httpx.Response:
    return demo_post(f"/admin/fix/{path}", body, {"X-Approved-By": approved_by, "X-Proposal-Id": proposal_id})


def demo_state():
    resp = httpx.get(URLS["orders_sync"] + "/admin/state", timeout=10)
    resp.raise_for_status()
    return resp.json()


def active_faults(state) -> list[dict]:
    """Active faults from GET /admin/state as [{kind, params}].

    Accepted shapes: {"faults": [...]}, {"active": [...]}, {"active_faults": [...]},
    a plain list, or a dict kind -> params under one of those keys.
    Each item is {"kind": ..., "params": {...}} (params may be missing)."""
    items = state
    if isinstance(state, dict):
        items = None
        for key in ("faults", "active", "active_faults"):
            if key in state:
                items = state[key]
                break
        if items is None:
            raise ValueError(f"/admin/state has no faults list (keys {sorted(state)})")
    if isinstance(items, dict):
        items = [{"kind": k, "params": v if isinstance(v, dict) else {}} for k, v in items.items()]
    if not isinstance(items, list):
        raise ValueError("/admin/state faults is not a list")
    out = []
    for it in items:
        if isinstance(it, str):
            out.append({"kind": it, "params": {}})
        elif isinstance(it, dict):
            out.append({"kind": it.get("kind"), "params": it.get("params") or {}})
    return out


def audit_list() -> list:
    resp = httpx.get(URLS["orders_sync"] + "/admin/audit", timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, dict):
        data = data.get("audit") or data.get("entries") or []
    return data


def audit_params(entry: dict) -> dict:
    p = entry.get("params")
    return p if isinstance(p, dict) else {}


def same_action(a: str | None, b: str | None) -> bool:
    return bool(a and b) and a.replace("-", "_") == b.replace("-", "_")


# ---------------------------------------------------------------- Grafana

class AlertBoard:
    """Reads the state of all 4 alert rules in one call and keeps every sample.

    States: 'normal', 'pending', 'firing', other Grafana states, 'missing'
    (rule not found), or None (the read failed)."""

    def __init__(self, names=ALERTS):
        self.names = tuple(names)
        self.url = URLS["grafana"] + RULES_PATH
        self.samples: list[dict] = []

    def read(self) -> dict:
        sample = {"t": round(time.time(), 1)}
        try:
            resp = httpx.get(self.url, timeout=10)
            resp.raise_for_status()
            groups = resp.json().get("data", {}).get("groups", [])
        except Exception as e:  # noqa: BLE001 - evidence keeps the reason
            sample["error"] = str(e)[:200]
            sample["states"] = {n: None for n in self.names}
            self.samples.append(sample)
            return sample["states"]
        found = {}
        for group in groups:
            for rule in group.get("rules", []):
                raw = (rule.get("state") or "").lower()
                found[rule.get("name")] = "normal" if raw in ("inactive", "normal", "ok") else raw
        sample["states"] = {n: found.get(n, "missing") for n in self.names}
        self.samples.append(sample)
        return sample["states"]


def rule_details() -> tuple[list[dict], str]:
    """Every Grafana-managed alert rule: title, query expressions, labels, annotations.
    First the ruler API (full rule), then the Prometheus-style list (query string)."""
    g = URLS["grafana"]
    try:
        resp = httpx.get(g + RULER_PATH, timeout=10)
        if resp.status_code == 200 and isinstance(resp.json(), dict):
            items = []
            for folder, groups in resp.json().items():
                for grp in groups or []:
                    for rule in grp.get("rules", []) or []:
                        ga = rule.get("grafana_alert") or {}
                        exprs = []
                        for d in ga.get("data", []) or []:
                            if d.get("datasourceUid") == "__expr__":
                                continue
                            model = d.get("model") or {}
                            q = model.get("expr") or model.get("query")
                            if isinstance(q, str) and q.strip():
                                exprs.append(q)
                        items.append({"title": ga.get("title"), "exprs": exprs,
                                      "labels": rule.get("labels") or {}, "annotations": rule.get("annotations") or {},
                                      "folder": folder, "group": grp.get("name")})
            if items:
                return items, "ruler"
    except Exception:  # noqa: BLE001 - fall back to the other API
        pass
    resp = httpx.get(g + RULES_PATH, timeout=10)
    resp.raise_for_status()
    items = []
    for group in resp.json().get("data", {}).get("groups", []):
        for rule in group.get("rules", []):
            query = rule.get("query") or ""
            items.append({"title": rule.get("name"), "exprs": [q.strip() for q in query.split(" | ") if q.strip()],
                          "labels": rule.get("labels") or {}, "annotations": rule.get("annotations") or {},
                          "folder": group.get("file"), "group": group.get("name")})
    return items, "prometheus-rules"


_PROMQL_KEYWORDS = {"by", "without", "on", "ignoring", "group_left", "group_right", "and", "or", "unless",
                    "bool", "offset", "inf", "nan", "atan2", "start", "end"}


def metric_names(expr: str) -> set[str]:
    """Metric names in a PromQL expression (not functions, labels, strings or keywords)."""
    s = re.sub(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|`[^`]*`', " ", expr or "")
    s = re.sub(r"\{[^}]*\}", " ", s)
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\b(by|without|on|ignoring|group_left|group_right)\s*\([^)]*\)", " ", s)
    names = set()
    for m in re.finditer(r"[A-Za-z_:][A-Za-z0-9_:]*", s):
        tok = m.group(0)
        if tok.lower() in _PROMQL_KEYWORDS:
            continue
        if m.start() > 0 and s[m.start() - 1].isdigit():  # the unit of 5m, or 1e3
            continue
        if re.match(r"\s*\(", s[m.end():]):  # a function call
            continue
        names.add(tok)
    return names


def find_dashboards(title_part: str) -> list[dict]:
    resp = httpx.get(URLS["grafana"] + "/api/search", params={"type": "dash-db", "query": ""}, timeout=10)
    resp.raise_for_status()
    return [d for d in resp.json() if title_part.lower() in (d.get("title") or "").lower()]


def dashboard_exprs(uid: str) -> list[str]:
    resp = httpx.get(URLS["grafana"] + f"/api/dashboards/uid/{uid}", timeout=10)
    resp.raise_for_status()
    found = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("expr", "query") and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(resp.json().get("dashboard", {}))
    return found


# ---------------------------------------------------------------- Loki

def _loki_url() -> str:
    base = URLS["loki"] or "http://lgtm:3100"
    if "/loki/api/v1" in base:
        base = base.split("/loki/api/v1")[0]
    return base + "/loki/api/v1/query_range"


def loki_lines(start_s: float, end_s: float, query: str = '{service_name=~".+"}', page: int = 5000,
               max_pages: int = 20) -> list[dict]:
    """All lines in the window, oldest first: {ts (s), line, stream, meta, labels}.

    `stream`: the stream labels. `meta`: structured metadata and parsed labels (asked
    for apart with the categorize-labels flag; an older Loki merges them into `stream`).
    `labels`: both merged."""
    out, start_ns, end_ns = [], int(start_s * 1e9), int(end_s * 1e9)
    for _ in range(max_pages):
        resp = httpx.get(_loki_url(), params={"query": query, "start": str(start_ns), "end": str(end_ns),
                                              "limit": str(page), "direction": "forward"},
                         headers={"X-Loki-Response-Encoding-Flags": "categorize-labels"}, timeout=30)
        resp.raise_for_status()
        batch = []
        for stream in resp.json().get("data", {}).get("result", []):
            labels = dict(stream.get("stream") or {})
            for value in stream.get("values", []):
                meta = {}
                if len(value) > 2 and isinstance(value[2], dict):
                    for part in value[2].values():
                        if isinstance(part, dict):
                            meta.update(part)
                batch.append({"ns": int(value[0]), "line": value[1], "stream": labels, "meta": meta,
                              "labels": {**labels, **meta}})
        batch.sort(key=lambda e: e["ns"])
        out.extend(batch)
        if len(batch) < page:
            break
        start_ns = batch[-1]["ns"] + 1
    for e in out:
        e["ts"] = e.pop("ns") / 1e9
    return out


def level_of(entry: dict) -> str:
    lab = entry.get("labels") or {}
    for key in ("severity_text", "detected_level", "level", "severity", "severity_number_text"):
        v = str(lab.get(key) or "").lower()
        if v:
            if v.startswith("warn"):
                return "warn"
            if v in ("error", "err", "fatal", "critical", "crit"):
                return "error"
            return v
    m = re.search(r"\b(WARN|WARNING|ERROR)\b", entry.get("line") or "")
    return {"WARN": "warn", "WARNING": "warn", "ERROR": "error"}.get(m.group(1)) if m else "unknown"


def service_of(entry: dict) -> str:
    lab = entry.get("labels") or {}
    return lab.get("service_name") or lab.get("job") or "?"


def loki_leak_text(entry: dict) -> str:
    """The line, every stream label and every structured metadata key and value."""
    parts = [entry.get("line") or ""]
    for src in (entry.get("stream") or {}, entry.get("meta") or {}, entry.get("labels") or {}):
        parts += [f"{k}={v}" for k, v in src.items()]
    return "\n".join(parts)


def loki_leaks(lines: list[dict]) -> list[str]:
    out = []
    for e in lines:
        hits = banned_hits(loki_leak_text(e))
        if hits:
            out.append(f"{(e.get('line') or '')[:120]} {e.get('labels')} -> {hits}"[:400])
    return out


def is_tls_noise(line: str) -> bool:
    """The constant TLS handshake warning of the background noise."""
    low = (line or "").lower()
    return "tls" in low and "handshake" in low


def _prom_base() -> str:
    return (URLS["prom"] or "http://lgtm:9090").rstrip("/")


def prom_series(start_s: float, end_s: float) -> list[dict]:
    """Label sets (with __name__) of every series that has data in the window."""
    resp = httpx.get(_prom_base() + "/api/v1/series",
                     params={"match[]": '{__name__=~".+"}', "start": str(start_s), "end": str(end_s)}, timeout=60)
    resp.raise_for_status()
    return [s for s in resp.json().get("data", []) if isinstance(s, dict)]


def prom_leaks(series: list[dict]) -> list[str]:
    """Series whose metric name, label names or label values hold a banned word."""
    out = []
    for s in series:
        hits = banned_hits("\n".join(f"{k}={v}" for k, v in s.items()))
        if hits:
            out.append(f"{s.get('__name__')} {s} -> {hits}"[:400])
    return out


def template(line: str) -> str:
    """The message text with numbers, hex ids, uuids and IPs replaced, so that one log
    statement with changing values counts once."""
    s = re.sub(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", "<uuid>", line or "", flags=re.I)
    s = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "<ip>", s)
    s = re.sub(r"\b(?=[0-9a-f]*\d)[0-9a-f]{6,}\b", "<hex>", s, flags=re.I)
    s = re.sub(r"\d+(?:\.\d+)*", "<n>", s)
    return " ".join(s.split())


# ---------------------------------------------------------------- text matching

def contains_token(text: str, value: str) -> bool:
    """The value appears in the text as a whole token (not as part of a longer id)."""
    if not value:
        return False
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(value) + r"(?![A-Za-z0-9_-])", text or "") is not None


def unescape_slack(text: str) -> str:
    return (text or "").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def field_line(text: str, name: str) -> str | None:
    """The rest of the line after '*Name*:' when the line STARTS with the field name
    (after spaces and * or _ marks). None when no line starts with it."""
    m = re.search(rf"^[ \t]*[*_]*{re.escape(name)}[*_]*[ \t]*:[ \t]*[*_]*[ \t]*(.*)$", text or "", re.I | re.M)
    return m.group(1) if m else None


def field_value(text: str, name: str) -> str | None:
    """The value of a '*Name*: `value`' line (the line must start with the field name)."""
    rest = field_line(text, name)
    if rest is None:
        return None
    q = re.match(r"`([^`]+)`", rest)
    if q:
        return q.group(1).strip()
    w = re.match(r"([A-Za-z0-9_.:/=-]+)", rest)
    return w.group(1) if w else None


def actions_in(text: str) -> set[str]:
    """Oracle actions (underscore name) named in the text, in either form."""
    found = set()
    for action in ACTIONS:
        if any(contains_token(text, f) for f in action_forms(action)):
            found.add(action)
    return found


def components_in(text: str) -> set[str]:
    return {c for c in COMPONENTS if contains_token(text, c)}


def blocks_text(message: dict, prefix: str, exact: bool = False) -> str:
    """Text of the blocks whose block_id starts with prefix (or equals it, with exact=True)."""
    parts = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for block in message.get("blocks") or []:
        bid = str(block.get("block_id") or "")
        if bid == prefix or (not exact and bid.startswith(prefix)):
            walk(block)
    return unescape_slack("\n".join(parts))


def evidence_excerpts(message: dict) -> list[str]:
    """Log excerpts from the root cause evidence block: the first `...` part of each
    line that is not a metric line."""
    text = blocks_text(message, "cinipal_root_cause_evidence")
    out = []
    for line in text.splitlines():
        if re.search(r"\bmetric\s+`", line):
            continue
        m = re.search(r"`([^`]+)`", line)
        if m:
            out.append(m.group(1))
    return out


def excerpt_variants(excerpt: str) -> list[str]:
    """The excerpt, plus the same text without a cut mark or the log helper's prefix."""
    variants = [excerpt]
    e = excerpt
    if e.endswith("...") and len(e) >= 290:
        e = e[:-3]
        variants.append(e)
    m = re.match(r"^\d{4}-\d\d-\d\dT[\d:.]+Z?\s+\S+\s+(.+)$", e)
    if m:
        variants.append(m.group(1))
    return [v for v in dict.fromkeys(variants) if len(v.strip()) >= 8]


# ---------------------------------------------------------------- Docker (the e2e container has the CLI and the socket)

def docker(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def compose_container_ids(service: str, include_stopped: bool = False) -> list[str]:
    args = ["ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
            "--filter", f"label=com.docker.compose.service={service}",
            "--filter", "label=com.docker.compose.oneoff=False"]
    if include_stopped:
        args.insert(1, "-a")
    return [x for x in docker(*args).stdout.split() if x]


def stop_services(services: list[str]) -> dict[str, list[str]]:
    stopped = {}
    for s in services:
        ids = compose_container_ids(s)
        if ids:
            docker("stop", *ids, timeout=180)
        stopped[s] = ids
    return stopped


def start_containers(ids: list[str]) -> bool:
    return not ids or docker("start", *ids, timeout=180).returncode == 0


def container_env_value(container_id: str, key: str) -> str | None:
    """One env value of a container. Only this key is returned; nothing else is read out."""
    res = docker("inspect", "--format", "{{json .Config.Env}}", container_id)
    if res.returncode != 0:
        return None
    for item in json.loads(res.stdout or "[]"):
        k, _, v = item.partition("=")
        if k == key:
            return v
    return None


# ---------------------------------------------------------------- connector and stand-in

def connector_connected() -> bool:
    try:
        resp = httpx.get(URLS["connector"] + "/healthz", timeout=5)
        return resp.json().get("socket_mode") == "connected"
    except Exception:  # noqa: BLE001
        return False


def standin_healthy() -> bool:
    try:
        return httpx.get(URLS["standin"] + "/healthz", timeout=5).status_code == 200
    except Exception:  # noqa: BLE001
        return False


def any_epoch(ts) -> float | None:
    """Seconds since epoch from seconds, ms, us or ns (number or text), or ISO text."""
    try:
        v = float(ts)
    except (TypeError, ValueError):
        return to_epoch(ts)
    if v > 1e17:
        return v / 1e9
    if v > 1e14:
        return v / 1e6
    if v > 1e11:
        return v / 1e3
    return v


def wait_for(fn, timeout: float, every: float = 2.0):
    deadline = time.time() + timeout
    while True:
        try:
            value = fn()
        except Exception:  # noqa: BLE001
            value = None
        if value:
            return value
        if time.time() >= deadline:
            return None
        time.sleep(every)


def standin_incidents() -> list[dict]:
    resp = httpx.get(URLS["standin"] + "/incidents", timeout=10)
    resp.raise_for_status()
    return resp.json()


def connector_events(channel: str) -> list[dict]:
    try:
        resp = httpx.get(URLS["connector"] + "/events", params={"channel": channel}, timeout=10)
        data = resp.json()
        return data.get("events", []) if isinstance(data, dict) else data
    except Exception:  # noqa: BLE001 - secondary source only
        return []


def last_event(events: list[dict], type_: str) -> dict | None:
    hits = [e for e in events if e.get("type") == type_]
    return hits[-1] if hits else None


# ---------------------------------------------------------------- agent proof (Docker daemon + Claude's own files)

def investigate_session_id(events: list[dict]) -> str | None:
    """agent_started.session_id of the investigate turn (the first agent_started when no turn is given)."""
    started = [e for e in events if e.get("type") == "agent_started"]

    def sid(e):
        d = e.get("data") if isinstance(e.get("data"), dict) else {}
        return e.get("session_id") or d.get("session_id")

    def turn(e):
        d = e.get("data") if isinstance(e.get("data"), dict) else {}
        return e.get("turn") or d.get("turn")

    inv = [e for e in started if turn(e) == "investigate"] or [e for e in started if not turn(e)]
    return next((sid(e) for e in inv if sid(e)), None)


def session_proof(watch, channel_id: str, wait_s: float = 60):
    """Verified session files of the channel (lib/transcript.verified_sessions), after the
    investigate container died, with the investigate session named by /events."""
    watch.wait_died(channel_id, "investigate", wait_s)
    sid = investigate_session_id(connector_events(channel_id))
    return verified_sessions(channel_id, watch.containers(channel_id), sid), sid


def logs_metrics_calls(session) -> list[dict]:
    """Tool calls of the session that ran cinipal-logs or cinipal-metrics."""
    out = []
    for c in session.tool_calls():
        blob = c.get("name", "") + " " + json.dumps(c.get("input"), default=str)
        if "cinipal-logs" in blob or "cinipal-metrics" in blob:
            out.append(c)
    return out


def agent_problems(watch, channel_id: str, turns: tuple = ("investigate",)) -> list[str]:
    """lib/containers.channel_problems (exact env allowlist, image, mode real, no docker.sock,
    no exec/cp, intruders) plus: every agent container has /kb mounted, read-only."""
    problems = channel_problems(watch, channel_id, "real", turns)
    for r in watch.containers(channel_id):
        if not r.get("inspected"):
            continue
        kb = [m for m in r.get("mounts") or [] if (m.get("dest") or "").rstrip("/") == "/kb"]
        if not kb:
            problems.append(f"{r.get('name')}: /kb is not mounted")
        elif any(m.get("rw") for m in kb) and not any("read-write" in p and r.get("name") in p for p in problems):
            problems.append(f"{r.get('name')}: /kb is mounted read-write")
    return problems


# ---------------------------------------------------------------- Slack (read with the stand-in's token)

def list_channels(reader) -> list[dict]:
    out, cursor = [], None
    for _ in range(20):
        kwargs = {"types": "public_channel", "exclude_archived": "true", "limit": 200}
        if cursor:
            kwargs["cursor"] = cursor
        resp = reader.call("conversations.list", **kwargs)
        out.extend(resp.get("channels", []))
        cursor = (resp.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            break
    return out


def channel_id_by_name(reader, name: str) -> str | None:
    return next((c["id"] for c in list_channels(reader) if c.get("name") == name), None)


def inc_channels_since(reader, since: float, creator: str | None = None, prefix: str = "inc-") -> list[dict]:
    """Open public channels with the prefix, created at or after `since` (by `creator` if given)."""
    out = []
    for c in list_channels(reader):
        if not (c.get("name") or "").startswith(prefix):
            continue
        if float(c.get("created") or 0) < int(since) - 1:
            continue
        if creator and c.get("creator") != creator:
            continue
        out.append({"id": c["id"], "name": c["name"], "created": c.get("created"), "creator": c.get("creator")})
    return out


def pinned_messages(reader, channel: str) -> tuple[list[dict], str]:
    """Pinned messages: pins.list, or the `pinned_to` field in the history when the token lacks pins:read."""
    try:
        resp = reader.call("pins.list", channel=channel)
        msgs = [it.get("message") for it in resp.get("items", []) if it.get("message")]
        return msgs, "pins.list"
    except SlackApiError as e:
        if e.response.get("error") not in ("missing_scope", "not_allowed_token_type"):
            raise
    msgs = reader.history(channel, limit=200)
    return [m for m in msgs if channel in (m.get("pinned_to") or [])], "history pinned_to"


def thread(reader, channel: str, ts: str) -> list[dict]:
    """The parent message first, then the replies."""
    return reader.call("conversations.replies", channel=channel, ts=ts, limit=200).get("messages", [])


def from_user(msgs: list[dict], user_id: str) -> list[dict]:
    return [m for m in msgs if m.get("user") == user_id]


def human_users(reader) -> list[str]:
    out = []
    for u in reader.users():
        if u.get("is_bot") or u.get("deleted") or u.get("id") == "USLACKBOT" or u.get("is_app_user"):
            continue
        out.append(u["id"])
    return out
