"""Pluggable agent backend registry, Codex verification-only guard, and daily turn cap (M13-08)."""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)

CODEX_MODEL = "gpt-6-luna"
CODEX_DAILY_TURN_CAP = 30
CURSOR_DEFAULT_MODEL = "composer-1"
CURSOR_MODELS = ("composer-1", "grok-code-fast-1")
DEFAULT_USAGE_FILE = Path("/data/backend-usage.json")

BACKENDS: dict[str, dict[str, Any]] = {
    "claude": {
        "verify_only": False,
        "daily_turn_cap": None,
        "fixed_model": None,
    },
    "codex": {
        "verify_only": True,
        "daily_turn_cap": CODEX_DAILY_TURN_CAP,
        "fixed_model": CODEX_MODEL,
    },
    "cursor": {
        "verify_only": False,
        "daily_turn_cap": None,
        "fixed_model": None,
    },
}


def normalize_backend(raw: str | None = None) -> str:
    """Return a validated backend slug ('claude', 'codex', or 'cursor')."""
    val = (raw if raw is not None else os.environ.get("AGENT_BACKEND", "claude")).strip().lower() or "claude"
    if val not in BACKENDS:
        raise ValueError(f"Unknown AGENT_BACKEND {val!r}; expected one of: {', '.join(sorted(BACKENDS))}")
    return val


def validate_production_backends() -> None:
    if os.environ.get("AGENT_MODE", "real") == "replay":
        return
    primary = normalize_backend()
    if BACKENDS[primary]["verify_only"]:
        raise ValueError("Set AGENT_BACKEND to a provider that can run investigations.")
    verifier = normalize_backend(os.environ.get("CINIPAL_VERIFY_BACKEND") or primary)
    credentials = {"cursor": "CURSOR_API_KEY", "claude": "CLAUDE_CODE_OAUTH_TOKEN", "codex": "CODEX_API_KEY"}
    for backend in {primary, verifier}:
        credential = credentials[backend]
        if not os.environ.get(credential, "").strip():
            raise ValueError(f"Set {credential} for the selected {backend} backend.")


def resolve_model(backend: str, requested_model: str | None = None) -> tuple[str, bool]:
    """Return (effective_model, ignored_override) for the given backend.

    Codex is hardcoded to `gpt-6-luna` regardless of AGENT_MODEL or host config.
    """
    b = normalize_backend(backend)
    fixed = BACKENDS[b].get("fixed_model")
    if fixed:
        req = (requested_model or "").strip()
        ignored = bool(req and req != fixed)
        return str(fixed), ignored
    default = CURSOR_DEFAULT_MODEL if b == "cursor" else "sonnet"
    return (requested_model or "").strip() or default, False


def assert_eval_allowed(backend: str | None = None) -> None:
    """Refuse evals/benchmarks on any verify_only backend (exit code 3, no override path)."""
    b = normalize_backend(backend)
    if BACKENDS[b].get("verify_only"):
        print("Codex is verification-only: no benchmarks", file=sys.stderr)
        raise SystemExit(3)


def build_codex_command(
    turn: str,
    *,
    schema_path: str | None = None,
    out_path: str = "/tmp/out.json",
    workdir: str = "/kb",
    requested_model: str | None = None,
) -> list[str]:
    """Build the read-only `codex exec` CLI command line, always pinned to `gpt-6-luna`."""
    model, _ = resolve_model("codex", requested_model)
    schema = schema_path or f"/opt/cinipal/schema-{turn}.json"
    return [
        "codex",
        "exec",
        "-m",
        model,
        "--json",
        "--ephemeral",
        "--skip-git-repo-check",
        "-s",
        "read-only",
        "-C",
        workdir,
        "--output-schema",
        schema,
        "-o",
        out_path,
    ]


def normalize_codex_stream(
    lines: list[str],
    *,
    turn: str,
    structured_output: dict[str, Any],
    session_id: str = "",
) -> dict[str, Any]:
    """Normalize Codex JSONL event stream + final structured JSON into a `cinipal_result` object."""
    input_tokens = 0
    output_tokens = 0
    cached_tokens = 0
    num_turns = 0
    sid = session_id

    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        if not sid and isinstance(ev.get("thread_id"), str):
            sid = ev["thread_id"]
        if ev.get("type") == "turn.completed":
            num_turns += 1
            usage = ev.get("usage") or {}
            input_tokens += int(usage.get("input_tokens") or 0)
            output_tokens += int(usage.get("output_tokens") or 0)
            cached_tokens += int(usage.get("cached_input_tokens") or 0)

    return {
        "type": "cinipal_result",
        "ok": True,
        "turn": turn,
        "backend": "codex",
        "model": CODEX_MODEL,
        "session_id": sid,
        "auth": "subscription",
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_input_tokens": cached_tokens,
            "cache_creation_input_tokens": 0,
        },
        "num_turns": num_turns or 1,
        "result": structured_output,
    }


def build_cursor_command(
    turn: str,
    *,
    requested_model: str | None = None,
    session_id: str | None = None,
    workdir: str = "/kb",
) -> list[str]:
    """Build the read-only `cursor-agent` CLI command line (never uses --force)."""
    model, _ = resolve_model("cursor", requested_model)
    cmd = [
        "cursor-agent",
        "-p",
        "--output-format",
        "stream-json",
        "--model",
        model,
        "--workspace",
        workdir,
    ]
    if turn != "investigate" and session_id:
        cmd.extend(["--resume", session_id])
    return cmd


def extract_last_json_object(text: str) -> dict[str, Any] | None:
    """Extract the last valid JSON object from Cursor assistant text (raw or fenced)."""
    text = text.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    for candidate in reversed(_FENCED_JSON_RE.findall(text)):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    decoder = json.JSONDecoder()
    last_obj: dict[str, Any] | None = None
    idx = 0
    while idx < len(text):
        brace = text.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, brace)
            if isinstance(obj, dict):
                last_obj = obj
            idx = end
        except json.JSONDecodeError:
            idx = brace + 1
    return last_obj


def validate_structured_output(obj: dict[str, Any], schema: dict[str, Any]) -> str | None:
    """Validate `obj` against JSON Schema `schema`. Returns None on success or an error string."""
    try:
        import jsonschema

        jsonschema.validate(instance=obj, schema=schema)
        return None
    except ModuleNotFoundError:
        # Lightweight fallback if jsonschema is not installed in the caller's environment.
        required = schema.get("required") or []
        missing = [k for k in required if k not in obj]
        if missing:
            return f"missing required fields: {', '.join(missing)}"
        return None
    except Exception as exc:  # jsonschema.ValidationError
        return f"schema validation failed: {getattr(exc, 'message', str(exc))}"


def normalize_cursor_stream(
    lines: list[str],
    *,
    turn: str,
    schema: dict[str, Any] | None = None,
    requested_model: str | None = None,
    session_id: str = "",
) -> dict[str, Any]:
    """Normalize Cursor `stream-json` lines into a `cinipal_result` object (M13-07)."""
    sid = session_id
    model = (requested_model or "").strip() or CURSOR_DEFAULT_MODEL
    assistant_texts: list[str] = []
    status_lines: list[str] = []
    usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }
    duration_ms: int | None = None
    num_turns = 0
    error = ""

    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue

        ev_sid = ev.get("session_id") or ev.get("chat_id") or ev.get("chatId")
        if not sid and isinstance(ev_sid, str) and ev_sid:
            sid = ev_sid
        if isinstance(ev.get("model"), str) and ev["model"]:
            model = ev["model"]

        ev_type = ev.get("type")
        if ev_type == "tool_call":
            tool_name = ev.get("tool") or ev.get("name") or "tool"
            status_lines.append(f"cursor tool_call: {tool_name}")
        elif ev_type == "assistant":
            num_turns += 1
            msg = ev.get("message")
            if isinstance(msg, dict):
                content = msg.get("content")
                if isinstance(content, str):
                    assistant_texts.append(content)
                elif isinstance(content, list):
                    parts = [
                        p.get("text", "")
                        for p in content
                        if isinstance(p, dict) and p.get("type") == "text"
                    ]
                    if parts:
                        assistant_texts.append("\n".join(parts))
            elif isinstance(ev.get("text"), str):
                assistant_texts.append(ev["text"])
        elif ev_type == "result":
            if ev.get("is_error") or ev.get("subtype") == "error":
                error = str(ev.get("error") or ev.get("result") or "cursor run failed")
            elif isinstance(ev.get("result"), str) and ev["result"]:
                assistant_texts.append(ev["result"])
            if isinstance(ev.get("duration_ms"), (int, float)):
                duration_ms = int(ev["duration_ms"])
            u = ev.get("usage")
            if isinstance(u, dict):
                usage["input_tokens"] = int(u.get("input_tokens") or 0)
                usage["output_tokens"] = int(u.get("output_tokens") or 0)
                usage["cache_read_input_tokens"] = int(u.get("cache_read_input_tokens") or 0)
                usage["cache_creation_input_tokens"] = int(u.get("cache_creation_input_tokens") or 0)

    if error:
        return {
            "type": "cinipal_result",
            "ok": False,
            "turn": turn,
            "backend": "cursor",
            "model": model,
            "session_id": sid,
            "error": error,
        }

    final_text = assistant_texts[-1] if assistant_texts else ""
    obj = extract_last_json_object(final_text)
    if obj is None:
        return {
            "type": "cinipal_result",
            "ok": False,
            "turn": turn,
            "backend": "cursor",
            "model": model,
            "session_id": sid,
            "error": "cursor output contained no JSON object",
        }

    if schema is not None:
        validation_err = validate_structured_output(obj, schema)
        if validation_err:
            return {
                "type": "cinipal_result",
                "ok": False,
                "turn": turn,
                "backend": "cursor",
                "model": model,
                "session_id": sid,
                "error": validation_err,
            }

    return {
        "type": "cinipal_result",
        "ok": True,
        "turn": turn,
        "backend": "cursor",
        "model": model,
        "session_id": sid,
        "auth": "subscription",
        "usage": usage,
        "duration_ms": duration_ms,
        "num_turns": num_turns or 1,
        "status_lines": status_lines,
        "result": obj,
    }


class DailyTurnCounter:
    """Enforce the UTC daily backend cap across processes."""

    def __init__(
        self,
        path: Path = DEFAULT_USAGE_FILE,
        *,
        clock: Callable[[], dt.datetime] | None = None,
        database_url: str | None = None,
        org_id: str | None = None,
    ) -> None:
        self.path = Path(path)
        self._clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
        self.database_url = database_url
        self.org_id = org_id

    def _today_key(self) -> str:
        return self._clock().astimezone(dt.timezone.utc).strftime("%Y-%m-%d")

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict):
            raise ValueError("invalid usage counter")
        return data

    @contextmanager
    def _file_lock(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_name(self.path.name + ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _save(self, data: dict[str, Any]) -> None:
        with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False, encoding="utf-8") as temp:
            tmp = Path(temp.name)
            try:
                json.dump(data, temp, sort_keys=True)
                temp.flush()
                os.fsync(temp.fileno())
                os.replace(tmp, self.path)
            finally:
                tmp.unlink(missing_ok=True)

    def count_today(self, backend: str) -> int:
        b = normalize_backend(backend)
        day = self._today_key()
        if self.database_url:
            import psycopg

            with psycopg.connect(self.database_url, connect_timeout=5) as conn:
                row = conn.execute(
                    "SELECT turns FROM backend_daily_turns WHERE org_id = %s AND backend = %s AND usage_day = %s",
                    (self.org_id, b, day),
                ).fetchone()
            return row[0] if row else 0
        return int((self._load().get(b) or {}).get(day, 0))

    def _increment(self, backend: str, day: str, cap: int) -> bool:
        if self.database_url:
            import psycopg

            with psycopg.connect(self.database_url, connect_timeout=5) as conn:
                return conn.execute(
                    "INSERT INTO backend_daily_turns (org_id, backend, usage_day, turns) VALUES (%s, %s, %s, 1)"
                    " ON CONFLICT (org_id, backend, usage_day) DO UPDATE SET turns = backend_daily_turns.turns + 1"
                    " WHERE backend_daily_turns.turns < %s RETURNING turns",
                    (self.org_id, backend, day, cap),
                ).fetchone() is not None
        with self._file_lock():
            data = self._load()
            per_day = data.setdefault(backend, {})
            current = per_day.get(day, 0)
            if type(current) is not int or current < 0:
                raise ValueError("invalid usage count")
            if current >= cap:
                return False
            per_day[day] = current + 1
            self._save(data)
            return True

    def check_and_increment(self, backend: str) -> tuple[bool, str]:
        """Check whether `backend` is within its daily cap; increment if allowed."""
        b = normalize_backend(backend)
        cap = BACKENDS[b].get("daily_turn_cap")
        if cap is None:
            return True, ""

        day = self._today_key()
        import psycopg

        try:
            granted = self._increment(b, day, int(cap))
        except (OSError, ValueError, AttributeError, psycopg.Error):
            return False, "Verification usage could not be recorded. No verification turn was started."
        if not granted:
            return (
                False,
                f"Codex daily turn cap reached ({cap}/{cap} turns on {day} UTC). "
                "Codex is verification-only; try again tomorrow or switch AGENT_BACKEND.",
            )
        return True, ""
