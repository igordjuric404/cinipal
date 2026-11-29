"""Claude Code's own session files (a source the product cannot fake; replay writes none).

The agent runs with CLAUDE_CONFIG_DIR=/state/claude and cwd /kb, so Claude Code
writes `/state/claude/projects/-kb/<session id>.jsonl` in the volume
`nucipal-agent-state-<channel id>`. A helper container prints every `*.jsonl`
under a `projects/` folder of that volume, each after a separator line.

Session format (tolerant): one JSON object per line. Entries of `type` user or
assistant have `message.content`: a string, or a list of items `text`,
`tool_use` {id, name, input} and `tool_result` {tool_use_id, content}.
Bad lines are skipped.

A session counts as proof only when `verified_sessions` accepts it: every
`sessionId` in it equals the file name stem, and every entry timestamp lies in
[started - 5 s, died + 5 s] of a real-mode agent container of that channel that
DockerWatch saw. The investigate session is the one named after
`agent_started.session_id` of the connector's /events, when that event exists.
"""
import json
import subprocess
import time
from datetime import datetime
from pathlib import PurePosixPath

from .dockerwatch import HELPER_LABEL_ARGS

SEP = "@@NUCIPAL-SESSION-FILE@@"
HELPER_IMAGE = "nucipal-e2e:latest"
WINDOW_SLACK = 5.0


def _epoch(ts) -> float | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _items(entry: dict) -> list[dict]:
    msg = entry.get("message")
    if not isinstance(msg, dict):
        return []
    content = msg.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [c for c in content if isinstance(c, dict)]
    return []


def _role(entry: dict) -> str:
    msg = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    return entry.get("type") if entry.get("type") in ("user", "assistant") else (msg.get("role") or "")


def _as_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict):
                parts.append(c.get("text") if isinstance(c.get("text"), str) else json.dumps(c, ensure_ascii=False))
            else:
                parts.append(str(c))
        return "\n".join(p for p in parts if p)
    if isinstance(content, dict):
        if isinstance(content.get("text"), str):
            return content["text"]
        out = [str(content.get(k)) for k in ("stdout", "stderr") if content.get(k)]
        return "\n".join(out) if out else json.dumps(content, ensure_ascii=False)
    return str(content)


def _strings(node) -> list[str]:
    """Every string leaf of a JSON value."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return []


class Session:
    def __init__(self, path: str, entries: list[dict]):
        self.path = path
        self.entries = entries
        self.stem = PurePosixPath(path).stem

    def problems(self, windows: list[tuple[float, float]]) -> list[str]:
        """Why this file cannot be used as proof ([] = it can)."""
        out = []
        ids = {e.get("sessionId") for e in self.entries if e.get("sessionId")}
        if not ids:
            out.append("no sessionId in the file")
        elif ids != {self.stem}:
            out.append(f"sessionId {sorted(ids)[:2]} differs from the file name {self.stem}")
        times = [t for t in (_epoch(e.get("timestamp")) for e in self.entries) if t]
        if not windows:
            out.append("no real-mode agent container of this channel")
        elif not times:
            out.append("no entry timestamps")
        else:
            outside = [t for t in times if not any(a <= t <= b for a, b in windows)]
            if outside:
                out.append(f"{len(outside)} of {len(times)} entries are outside every real agent container's run time")
        return out

    def first_ts(self) -> float:
        times = [t for t in (_epoch(e.get("timestamp")) for e in self.entries) if t]
        return min(times) if times else 0.0

    def user_texts(self, since: float | None = None) -> list[str]:
        """Text the user (the connector's prompt) sent, without tool results and meta lines."""
        out = []
        for e in self.entries:
            if _role(e) != "user" or e.get("isMeta"):
                continue
            if since is not None and (_epoch(e.get("timestamp")) or 0) < since:
                continue
            texts = [i.get("text") for i in _items(e) if i.get("type") == "text" and isinstance(i.get("text"), str)]
            text = "\n".join(t for t in texts if t)
            if text.strip():
                out.append(text)
        return out

    def first_user_text(self) -> str:
        texts = self.user_texts()
        return texts[0] if texts else ""

    def _results(self) -> dict[str, str]:
        found = {}
        for e in self.entries:
            if _role(e) != "user":
                continue
            results = [i for i in _items(e) if i.get("type") == "tool_result"]
            for i in results:
                text = _as_text(i.get("content"))
                # Claude Code may shorten long output in `content`; `toolUseResult` keeps stdout.
                # It belongs to the entry, so use it only when the entry holds one result.
                if len(results) == 1 and e.get("toolUseResult") is not None:
                    extra = _as_text(e.get("toolUseResult"))
                    if extra.strip() and extra not in text:
                        text = (text + "\n" + extra).strip("\n")
                tid = i.get("tool_use_id") or ""
                found[tid] = (found.get(tid, "") + "\n" + text).strip("\n") if tid in found else text
        return found

    def tool_calls(self) -> list[dict]:
        results = self._results()
        calls = []
        for e in self.entries:
            if _role(e) != "assistant":
                continue
            for i in _items(e):
                if i.get("type") != "tool_use":
                    continue
                inp = i.get("input") if isinstance(i.get("input"), dict) else {"_raw": i.get("input")}
                calls.append({"name": i.get("name") or "", "input": inp, "result": results.get(i.get("id") or "", ""),
                              "id": i.get("id") or "", "ts": _epoch(e.get("timestamp"))})
        return calls

    def assistant_strings(self, since: float | None = None) -> list[str]:
        """Assistant text items and every string inside its tool inputs (for example the structured output)."""
        out = []
        for e in self.entries:
            if _role(e) != "assistant":
                continue
            t = _epoch(e.get("timestamp"))
            if since is not None and (t is None or t < since):
                continue
            for i in _items(e):
                if i.get("type") == "text" and isinstance(i.get("text"), str):
                    out.append(i["text"])
                elif i.get("type") == "tool_use":
                    out.extend(_strings(i.get("input")))
        return out

    def text(self) -> str:
        parts = list(self.user_texts())
        for e in self.entries:
            if _role(e) == "assistant":
                for i in _items(e):
                    if i.get("type") == "text" and isinstance(i.get("text"), str):
                        parts.append(i["text"])
        for c in self.tool_calls():
            parts.append(f"{c['name']} {json.dumps(c['input'], ensure_ascii=False)}")
            parts.append(c["result"])
        return "\n".join(p for p in parts if p)

    def summary(self, max_chars: int = 2000) -> dict:
        """A small view for the evidence folder."""
        return {
            "path": self.path,
            "stem": self.stem,
            "entries": len(self.entries),
            "first_ts": self.first_ts(),
            "user_texts": [t[:max_chars] for t in self.user_texts()],
            "tool_calls": [{"name": c["name"], "input": c["input"], "result": c["result"][:max_chars], "ts": c["ts"]}
                           for c in self.tool_calls()],
        }


def volume_exists(name: str) -> bool:
    return subprocess.run(["docker", "volume", "inspect", name], capture_output=True).returncode == 0


def read_sessions(channel_id: str) -> list[Session]:
    vol = f"nucipal-agent-state-{channel_id}"
    if not volume_exists(vol):  # `docker run -v` would create it; do not.
        return []
    script = (f"find /s -type f -name '*.jsonl' -path '*/projects/*' | sort | "
              f"while IFS= read -r f; do printf '\\n{SEP} %s\\n' \"$f\"; cat \"$f\"; done")
    out = subprocess.run(["docker", "run", "--rm", *HELPER_LABEL_ARGS, "-v", f"{vol}:/s:ro", "--entrypoint", "sh",
                          HELPER_IMAGE, "-c", script], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(f"session reader failed: {(out.stderr or '').strip()[:300]}")
    sessions: list[Session] = []
    path, entries = None, []
    for line in out.stdout.splitlines():
        if line.startswith(SEP):
            if path is not None:
                sessions.append(Session(path, entries))
            path = "/state" + line[len(SEP):].strip()[len("/s"):]
            entries = []
            continue
        line = line.strip()
        if path is None or not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    if path is not None:
        sessions.append(Session(path, entries))
    return sorted(sessions, key=lambda s: s.first_ts())


class SessionProof:
    """The session files of one channel, split into usable proof and the rest."""

    def __init__(self, sessions: list[Session], good: list[Session], investigate: Session | None, notes: list[str]):
        self.all, self.good, self.investigate, self.notes = sessions, good, investigate, notes

    def summary(self) -> dict:
        return {"good": [s.summary() for s in self.good],
                "rejected": [s.summary() for s in self.all if s not in self.good],
                "investigate": self.investigate.path if self.investigate else None, "notes": self.notes}


def real_windows(containers: list[dict]) -> list[tuple[float, float]]:
    """[started - 5 s, died + 5 s] of every real-mode agent container (still running: until now + 5 s)."""
    return [(r["started"] - WINDOW_SLACK, (r.get("died") or time.time()) + WINDOW_SLACK)
            for r in containers if r.get("agent_mode") == "real" and r.get("started")]


def verified_sessions(channel_id: str, containers: list[dict], investigate_sid: str | None = None) -> SessionProof:
    """Read the channel's session files and keep those that pass Session.problems().

    `containers`: DockerWatch.containers(channel_id). `investigate_sid`: the
    agent_started.session_id of /events, or None when there is no such event."""
    sessions = read_sessions(channel_id)
    windows = real_windows(containers)
    good, notes = [], []
    for s in sessions:
        why = s.problems(windows)
        if why:
            notes.append(f"{s.path} not used as proof: {'; '.join(why)}")
        else:
            good.append(s)
    if investigate_sid:
        inv = next((s for s in good if s.stem == investigate_sid), None)
        if inv is None:
            notes.append(f"no usable session file named after agent_started.session_id {investigate_sid}")
    else:
        inv = good[0] if good else None
        notes.append("no agent_started.session_id in /events; the earliest usable session is the investigate one")
    return SessionProof(sessions, good, inv, notes)
