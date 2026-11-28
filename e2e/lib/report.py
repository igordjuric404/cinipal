"""Check results: one printed line per check, and the evidence folder."""
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import RUNS_DIR, redact, write_json

PASS, FAIL, SKIPPED = "pass", "fail", "skipped"


class Report:
    def __init__(self, label: str):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.run_dir: Path = RUNS_DIR / f"{stamp}-{label}"
        self.checks: list[dict] = []
        self.notes: list[str] = []
        self.started = time.time()

    def record(self, number, name: str, status: str, seconds: float | None = None,
               limit: float | None = None, note: str = "") -> dict:
        check = {
            "number": number, "name": name, "status": status,
            "seconds": None if seconds is None else round(seconds, 1),
            "limit_seconds": limit, "note": redact(note),
        }
        self.checks.append(check)
        sec = "-" if seconds is None else f"{seconds:.1f}s"
        lim = "-" if limit is None else f"{limit:g}s"
        line = f"[{str(number):>2}] {status.upper():<7} {name}  ({sec} / limit {lim})"
        if note:
            line += f"  {redact(note)}"
        print(line, flush=True)
        return check

    def failed(self) -> bool:
        return any(c["status"] == FAIL for c in self.checks)

    def write(self, extra: dict[str, object], outcome: str) -> Path:
        """Write result.json, the extra JSON files, and summary.md."""
        self.run_dir.mkdir(parents=True, exist_ok=True)
        write_json(self.run_dir / "result.json", {
            "outcome": outcome,
            "started_utc": datetime.fromtimestamp(self.started, timezone.utc).isoformat(),
            "checks": self.checks,
            "notes": self.notes,
        })
        for name, data in extra.items():
            write_json(self.run_dir / name, data)
        lines = [f"# e2e run {self.run_dir.name}", "", f"Outcome: **{outcome}**", "",
                 "| # | Check | Status | Seconds | Limit | Note |", "|---|---|---|---|---|---|"]
        for c in self.checks:
            note = (c["note"] or "").replace("|", "/").replace("\n", " ")
            lines.append(f"| {c['number']} | {c['name']} | {c['status']} | {c['seconds'] if c['seconds'] is not None else '-'}"
                         f" | {c['limit_seconds'] if c['limit_seconds'] is not None else '-'} | {note} |")
        if self.notes:
            lines += ["", "Notes:", ""] + [f"- {n}" for n in self.notes]
        (self.run_dir / "summary.md").write_text(redact("\n".join(lines)) + "\n")
        print(f"Evidence: {self.run_dir}", flush=True)
        return self.run_dir


def poll(deadline: float, fn, every: float = 2.0):
    """Call fn() until it returns a truthy value or the deadline (time.time()) passes."""
    while True:
        try:
            value = fn()
        except Exception as e:  # noqa: BLE001 - a failed read is retried until the deadline
            value = None
            poll.last_error = f"{type(e).__name__}: {e}"[:300]
        if value:
            return value
        if time.time() >= deadline:
            return None
        time.sleep(every)


poll.last_error = ""
