"""M06-07: 30-day retention of audit events (Postgres partition pruning and interim JSONL pruning).

Scheduled execution on Postgres plugs into DBOS Python scheduled workflows (D25) via
`run_retention_job` and `RETENTION_CRON` rather than a custom polling scheduler.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import threading

from .store import PostgresStore, database_url_from_env
from .store import audit as store_audit
from .store.db import now_utc

CONFIG_KEY = "audit.retention_days"
ENV_KEY = "AUDIT_RETENTION_DAYS"
DEFAULT_RETENTION_DAYS = 30
MIN_RETENTION_DAYS = 30
DEFAULT_JSONL_PRUNE_INTERVAL_S = 3600
RETENTION_CRON = "15 0 * * *"


@dataclass(frozen=True)
class RetentionResult:
    cutoff: datetime
    retention_days: int
    dropped_partitions: list[str]
    deleted_rows: int | None


def _parse_retention_days(raw) -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{CONFIG_KEY} must be an integer >= {MIN_RETENTION_DAYS}")
    if isinstance(raw, int):
        days = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            days = int(raw.strip())
        except ValueError as exc:
            raise ValueError(f"{CONFIG_KEY} must be an integer >= {MIN_RETENTION_DAYS}") from exc
    else:
        raise ValueError(f"{CONFIG_KEY} must be an integer >= {MIN_RETENTION_DAYS}")
    if days < MIN_RETENTION_DAYS:
        raise ValueError(f"{CONFIG_KEY} must be at least {MIN_RETENTION_DAYS}, got {days}")
    return days


def resolve_retention_days(
    retention_days: int | str | None = None,
    *,
    config: Mapping | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """Resolve `audit.retention_days` (default 30, minimum 30)."""
    if retention_days is not None:
        return _parse_retention_days(retention_days)
    if config is not None:
        if CONFIG_KEY in config and config[CONFIG_KEY] is not None:
            return _parse_retention_days(config[CONFIG_KEY])
        audit_cfg = config.get("audit")
        if isinstance(audit_cfg, Mapping) and audit_cfg.get("retention_days") is not None:
            return _parse_retention_days(audit_cfg["retention_days"])
    source_env = os.environ if env is None else env
    raw_env = source_env.get(ENV_KEY, "").strip()
    if raw_env:
        return _parse_retention_days(raw_env)
    return DEFAULT_RETENTION_DAYS


def retention_cutoff(
    now: datetime | None = None,
    *,
    retention_days: int = DEFAULT_RETENTION_DAYS,
) -> datetime:
    """UTC timestamp before which audit records are expired."""
    days = _parse_retention_days(retention_days)
    ref = now_utc() if now is None else now
    if ref.tzinfo is None:
        raise ValueError("now must have a time zone")
    return ref.astimezone(timezone.utc) - timedelta(days=days)


def partition_is_expired(partition_day: date, cutoff: datetime) -> bool:
    """True when the entire UTC day [partition_day, partition_day + 1) is at or before `cutoff`."""
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must have a time zone")
    day_end = datetime(partition_day.year, partition_day.month, partition_day.day, tzinfo=timezone.utc) + timedelta(
        days=1
    )
    return day_end <= cutoff.astimezone(timezone.utc)


def run_retention_job(
    store,
    *,
    retention_days: int | str | None = None,
    config: Mapping | None = None,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> RetentionResult:
    """Drop expired audit partitions (Postgres, as `audit_retention`) or rows (MemoryStore). Idempotent."""
    days = resolve_retention_days(retention_days, config=config, env=env)
    cutoff = retention_cutoff(now, retention_days=days)
    outcome = store_audit.prune_audit_events(store, cutoff)
    return RetentionResult(
        cutoff=cutoff,
        retention_days=days,
        dropped_partitions=outcome["dropped_partitions"],
        deleted_rows=outcome["deleted_rows"],
    )


def _line_timestamp(line: str) -> datetime | None:
    try:
        record = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(record, dict):
        return None
    raw_ts = record.get("time") or record.get("ts")
    if not isinstance(raw_ts, str) or not raw_ts.strip():
        return None
    try:
        parsed = datetime.fromisoformat(raw_ts)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def prune_jsonl_file(
    path: str | Path,
    *,
    retention_days: int | str | None = None,
    config: Mapping | None = None,
    env: Mapping[str, str] | None = None,
    now: datetime | None = None,
) -> int:
    """Prune lines older than the retention cutoff from a JSONL audit log. Atomic rewrite; idempotent."""
    days = resolve_retention_days(retention_days, config=config, env=env)
    cutoff = retention_cutoff(now, retention_days=days)
    target = Path(path)
    if not target.is_file():
        return 0

    kept: list[str] = []
    removed = 0
    with target.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            ts = _line_timestamp(line)
            if ts is not None and ts < cutoff:
                removed += 1
            else:
                kept.append(line)

    if removed == 0:
        return 0

    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            tmp.writelines(kept)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return removed


class JsonlRetentionPruner:
    """Interim JSONL writer/pruner that prunes lines older than retention_days under one lock,
    at most once per `min_interval_s` (default 1 hour)."""

    def __init__(
        self,
        path: str | Path,
        *,
        retention_days: int | str | None = None,
        config: Mapping | None = None,
        env: Mapping[str, str] | None = None,
        min_interval_s: float = DEFAULT_JSONL_PRUNE_INTERVAL_S,
        lock=None,
        clock: Callable[[], datetime] = now_utc,
    ) -> None:
        self.path = Path(path)
        self.retention_days = resolve_retention_days(retention_days, config=config, env=env)
        self.min_interval = timedelta(seconds=min_interval_s)
        self.lock = lock if lock is not None else threading.Lock()
        self.clock = clock
        self._last_pruned_at: datetime | None = None

    def _prune_locked(self, *, force: bool = False) -> int | None:
        now = self.clock()
        if now.tzinfo is None:
            raise ValueError("clock must return a timezone-aware datetime")
        now = now.astimezone(timezone.utc)
        if not force and self._last_pruned_at is not None and (now - self._last_pruned_at) < self.min_interval:
            return None
        removed = prune_jsonl_file(self.path, retention_days=self.retention_days, now=now)
        self._last_pruned_at = now
        return removed

    def maybe_prune(self, *, force: bool = False) -> int | None:
        with self.lock:
            return self._prune_locked(force=force)

    def append(self, record: dict) -> int | None:
        line = json.dumps(record, default=str) + "\n"
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line)
            return self._prune_locked(force=False)


def main() -> None:
    store = PostgresStore(database_url_from_env())
    result = run_retention_job(store)
    print(
        f"audit retention: cutoff={result.cutoff.isoformat()} "
        f"dropped_partitions={len(result.dropped_partitions)} ({', '.join(result.dropped_partitions)})",
        flush=True,
    )


if __name__ == "__main__":
    main()
