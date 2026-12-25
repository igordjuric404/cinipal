"""Pre-start usage limit check with atomic reservation and fail-open (M12-06).

Checks org and owner limits for a new investigation's trigger class before any
agent container starts. On allow, checks and reserves the usage unit in a
single transaction with row locks on `usage_counters` so concurrent starts
cannot both take the last unit. On store error or a read exceeding the
fail-open timeout (default 500 ms), returns `unavailable` so the investigation
runs without reporting a limit.
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from . import metering
from . import messages as M
from .store import events as store_events
from .store import limits as store_limits
from .store.db import now_utc, to_iso

DEFAULT_LIMIT_READ_TIMEOUT_MS = 500


def default_timeout_ms() -> int:
    raw = os.environ.get("LIMIT_CHECK_TIMEOUT_MS", "").strip()
    if not raw:
        return DEFAULT_LIMIT_READ_TIMEOUT_MS
    try:
        val = int(raw)
        return val if val > 0 else DEFAULT_LIMIT_READ_TIMEOUT_MS
    except ValueError:
        return DEFAULT_LIMIT_READ_TIMEOUT_MS


@dataclass(frozen=True)
class LimitCheckResult:
    """Outcome of `check_before_start`: 'allow', 'refuse', or 'unavailable'."""

    decision: str
    reason: str | None = None
    scope: str | None = None
    scope_id: str | None = None
    window: str | None = None
    resets_at: datetime | None = None
    limit_value: int | None = None
    used: int | None = None
    trigger_class: str | None = None
    state: str | None = None
    error: str | None = None
    reserved: bool = False
    unit: dict[str, Any] | None = None

    @property
    def allowed(self) -> bool:
        return self.decision == "allow"

    @property
    def refused(self) -> bool:
        return self.decision == "refuse"

    @property
    def is_unavailable(self) -> bool:
        return self.decision == "unavailable"

    @property
    def should_start(self) -> bool:
        return self.decision in ("allow", "unavailable")

    @classmethod
    def allow(
        cls,
        *,
        trigger_class: str | None = None,
        state: str = "ok",
        reserved: bool = False,
        unit: dict[str, Any] | None = None,
    ) -> LimitCheckResult:
        return cls(
            decision="allow",
            trigger_class=trigger_class,
            state=state,
            reserved=reserved,
            unit=unit,
        )

    @classmethod
    def refuse(
        cls,
        *,
        reason: str,
        scope: str,
        window: str,
        resets_at: datetime | None,
        scope_id: str | None = None,
        limit_value: int | None = None,
        used: int | None = None,
        trigger_class: str | None = None,
        state: str | None = None,
    ) -> LimitCheckResult:
        return cls(
            decision="refuse",
            reason=reason,
            scope=scope,
            scope_id=scope_id,
            window=window,
            resets_at=resets_at,
            limit_value=limit_value,
            used=used,
            trigger_class=trigger_class,
            state=state,
            reserved=False,
        )

    @classmethod
    def unavailable(
        cls,
        *,
        trigger_class: str | None = None,
        error: str | None = None,
    ) -> LimitCheckResult:
        return cls(
            decision="unavailable",
            trigger_class=trigger_class,
            state="unavailable",
            error=error,
            reserved=False,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reason": self.reason,
            "scope": self.scope,
            "scope_id": self.scope_id,
            "window": self.window,
            "resets_at": to_iso(self.resets_at, timespec="milliseconds"),
            "limit_value": self.limit_value,
            "used": self.used,
            "trigger_class": self.trigger_class,
            "state": self.state,
            "error": self.error,
            "reserved": self.reserved,
        }


def _refusal_reason(scope_type: str, state: str) -> str:
    if state == "blocked_zero":
        return f"{scope_type}_limit_zero"
    if state == "blocked_until_raised_or_reset":
        return f"{scope_type}_limit_exceeded"
    return f"{scope_type}_limit_exhausted"


def _ensure_utc(at: datetime | None) -> datetime:
    if at is None:
        return now_utc()
    if at.tzinfo is None:
        return at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc)


def resolve_owner_ids(
    trigger_class: str,
    principal: Any = None,
    *,
    starter_id: str | None = None,
    worker_id: str | None = None,
) -> tuple[str | None, str | None]:
    """Resolve (starter_id, worker_id) for `trigger_class` and `principal`.

    Auto investigations have no owner (both None).
    Service accounts are excluded as Enterprise features (EPIC.md).
    """
    store_limits.validate_trigger_class(trigger_class)
    kind = metering._principal_kind(principal)
    if kind == "service_account":
        raise ValueError("service-account triggers are excluded (Enterprise feature)")

    if trigger_class == "auto":
        return None, None

    if trigger_class == "human":
        if starter_id:
            return str(starter_id), None
        if isinstance(principal, str) and principal.strip():
            return principal.strip(), None
        resolved = metering.resolve_starter_id("human", principal)
        return resolved, None

    # worker
    if worker_id:
        return None, str(worker_id)
    if isinstance(principal, str) and principal.strip():
        return None, principal.strip()
    if isinstance(principal, dict):
        wid = principal.get("worker_id") or principal.get("id")
        return None, str(wid) if wid else None
    if principal is not None:
        wid = getattr(principal, "worker_id", None) or getattr(principal, "id", None)
        return None, str(wid) if wid else None
    return None, None


def _build_refusal(check: store_limits.WindowHeadroom, trigger_class: str) -> LimitCheckResult:
    return LimitCheckResult.refuse(
        reason=_refusal_reason(check.scope_type, check.state),
        scope=check.scope_type,
        scope_id=check.scope_id,
        window=check.window,
        resets_at=check.resets_at,
        limit_value=check.value,
        used=check.used,
        trigger_class=trigger_class,
        state=check.state,
    )


def _check_and_reserve_memory(
    store,
    org_id: str,
    trigger_class: str,
    scopes: list[tuple[str, str]],
    *,
    investigation_id: str | None,
    trigger_source: str | None,
    starter_id: str | None,
    unit_id: str | None,
    at: datetime,
    reserve: bool,
) -> LimitCheckResult:
    with store.db.lock:
        if investigation_id is not None and investigation_id in store.db.investigation_units:
            existing = store.db.investigation_units[investigation_id]
            return LimitCheckResult.allow(
                trigger_class=trigger_class,
                state="ok",
                reserved=True,
                unit=metering._norm_unit_row(existing),
            )

        org = store.db.orgs.get(org_id)
        tz_name = str(org.get("timezone")) if org and org.get("timezone") else store_limits.DEFAULT_TIMEZONE

        checks: list[store_limits.WindowHeadroom] = []
        first_failure: store_limits.WindowHeadroom | None = None

        for scope_type, scope_id in scopes:
            for window in store_limits.WINDOWS:
                window_start, resets_at = store_limits.window_bounds(at, window, tz_name)
                limit_row = store.db.limits.get((org_id, scope_type, scope_id, trigger_class, window))
                value = limit_row["value"] if limit_row is not None else None
                counter_row = store.db.usage_counters.get(
                    (org_id, scope_type, scope_id, trigger_class, window, window_start)
                )
                used = int(counter_row["used"]) if counter_row is not None else 0
                check = store_limits.evaluate_window_headroom(
                    value,
                    used,
                    scope_type=scope_type,
                    scope_id=scope_id,
                    trigger_class=trigger_class,
                    window=window,
                    window_start=window_start,
                    resets_at=resets_at,
                )
                checks.append(check)
                if not check.headroom and first_failure is None:
                    first_failure = check

        if first_failure is not None:
            return _build_refusal(first_failure, trigger_class)

        unit_row: dict[str, Any] | None = None
        if reserve:
            if investigation_id is not None:
                uid = unit_id or str(uuid.uuid4())
                src = trigger_source or ("alert" if trigger_class == "auto" else "worker" if trigger_class == "worker" else "api_user")
                row = {
                    "unit_id": uid,
                    "org_id": org_id,
                    "investigation_id": investigation_id,
                    "trigger_class": trigger_class,
                    "trigger_source": src,
                    "starter_id": starter_id if trigger_class == "human" else None,
                    "created_at": at,
                }
                store.db.investigation_units[investigation_id] = row
                inv = store.db.investigations.get(investigation_id)
                if inv and inv["org_id"] == org_id:
                    inv["metered"] = True
                    inv["updated_at"] = at
                unit_row = metering._norm_unit_row(row)
            store_limits.increment_usage_counters_in_memory(
                store.db,
                org_id,
                scopes,
                trigger_class,
                at,
                tz_name=tz_name,
            )

        all_unlimited = bool(checks) and all(c.state == "unlimited" for c in checks)
        return LimitCheckResult.allow(
            trigger_class=trigger_class,
            state="unlimited" if all_unlimited else "ok",
            reserved=reserve,
            unit=unit_row,
        )


def _check_and_reserve_postgres(
    store,
    org_id: str,
    trigger_class: str,
    scopes: list[tuple[str, str]],
    *,
    investigation_id: str | None,
    trigger_source: str | None,
    starter_id: str | None,
    unit_id: str | None,
    at: datetime,
    reserve: bool,
    timeout_ms: int,
) -> LimitCheckResult:
    # Deterministic lock order prevents deadlocks across concurrent starts.
    ordered_scopes = sorted(set(scopes), key=lambda s: (s[0], s[1]))
    with store.connection() as conn:
        if timeout_ms > 0:
            conn.execute("SELECT set_config('statement_timeout', %s, true)", (f"{int(timeout_ms)}ms",))

        if investigation_id is not None:
            existing = conn.execute(
                """
                SELECT unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                FROM investigation_units
                WHERE org_id = %s AND investigation_id = %s
                """,
                (org_id, investigation_id),
            ).fetchone()
            if existing is not None:
                return LimitCheckResult.allow(
                    trigger_class=trigger_class,
                    state="ok",
                    reserved=True,
                    unit=metering._norm_unit_row(existing),
                )

        org_row = conn.execute(
            "SELECT timezone FROM orgs WHERE org_id = %s",
            (org_id,),
        ).fetchone()
        tz_name = str(org_row["timezone"]) if org_row and org_row.get("timezone") else store_limits.DEFAULT_TIMEZONE

        locked_windows: list[tuple[str, str, str, datetime, datetime]] = []
        checks_by_key: dict[tuple[str, str, str], store_limits.WindowHeadroom] = {}

        for scope_type, scope_id in ordered_scopes:
            for window in store_limits.WINDOWS:
                window_start, resets_at = store_limits.window_bounds(at, window, tz_name)
                locked_windows.append((scope_type, scope_id, window, window_start, resets_at))

                # Ensure the counter row exists so FOR UPDATE always acquires a row lock.
                conn.execute(
                    """
                    INSERT INTO usage_counters (
                        org_id, scope_type, scope_id, trigger_class, "window", window_start, used
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 0)
                    ON CONFLICT (org_id, scope_type, scope_id, trigger_class, "window", window_start)
                    DO NOTHING
                    """,
                    (org_id, scope_type, scope_id, trigger_class, window, window_start),
                )
                counter_row = conn.execute(
                    """
                    SELECT used
                    FROM usage_counters
                    WHERE org_id = %s
                      AND scope_type = %s
                      AND scope_id = %s
                      AND trigger_class = %s
                      AND "window" = %s
                      AND window_start = %s
                    FOR UPDATE
                    """,
                    (org_id, scope_type, scope_id, trigger_class, window, window_start),
                ).fetchone()
                used = int(counter_row["used"]) if counter_row is not None else 0

                limit_row = conn.execute(
                    """
                    SELECT value
                    FROM limits
                    WHERE org_id = %s
                      AND scope_type = %s
                      AND scope_id = %s
                      AND trigger_class = %s
                      AND "window" = %s
                    """,
                    (org_id, scope_type, scope_id, trigger_class, window),
                ).fetchone()
                value = limit_row["value"] if limit_row is not None else None

                check = store_limits.evaluate_window_headroom(
                    value,
                    used,
                    scope_type=scope_type,
                    scope_id=scope_id,
                    trigger_class=trigger_class,
                    window=window,
                    window_start=window_start,
                    resets_at=resets_at,
                )
                checks_by_key[(scope_type, scope_id, window)] = check

        checks: list[store_limits.WindowHeadroom] = []
        first_failure: store_limits.WindowHeadroom | None = None
        for scope_type, scope_id in scopes:
            for window in store_limits.WINDOWS:
                check = checks_by_key[(scope_type, scope_id, window)]
                checks.append(check)
                if not check.headroom and first_failure is None:
                    first_failure = check

        if first_failure is not None:
            conn.rollback()
            return _build_refusal(first_failure, trigger_class)

        unit_row: dict[str, Any] | None = None
        should_increment = reserve
        if reserve and investigation_id is not None:
            uid = unit_id or str(uuid.uuid4())
            src = trigger_source or ("alert" if trigger_class == "auto" else "worker" if trigger_class == "worker" else "api_user")
            inserted = conn.execute(
                """
                INSERT INTO investigation_units (
                    unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (investigation_id) DO NOTHING
                RETURNING unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                """,
                (
                    uid,
                    org_id,
                    investigation_id,
                    trigger_class,
                    src,
                    starter_id if trigger_class == "human" else None,
                    at,
                ),
            ).fetchone()
            if inserted is not None:
                unit_row = metering._norm_unit_row(inserted)
                conn.execute(
                    """
                    UPDATE investigations
                    SET metered = true, updated_at = now()
                    WHERE org_id = %s AND id = %s
                    """,
                    (org_id, investigation_id),
                )
            else:
                should_increment = False
                existing = conn.execute(
                    """
                    SELECT unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                    FROM investigation_units
                    WHERE org_id = %s AND investigation_id = %s
                    """,
                    (org_id, investigation_id),
                ).fetchone()
                if existing is not None:
                    unit_row = metering._norm_unit_row(existing)

        if should_increment:
            for scope_type, scope_id, window, window_start, _ in locked_windows:
                conn.execute(
                    """
                    UPDATE usage_counters
                    SET used = used + 1
                    WHERE org_id = %s
                      AND scope_type = %s
                      AND scope_id = %s
                      AND trigger_class = %s
                      AND "window" = %s
                      AND window_start = %s
                    """,
                    (org_id, scope_type, scope_id, trigger_class, window, window_start),
                )

        all_unlimited = bool(checks) and all(c.state == "unlimited" for c in checks)
        return LimitCheckResult.allow(
            trigger_class=trigger_class,
            state="unlimited" if all_unlimited else "ok",
            reserved=reserve,
            unit=unit_row,
        )


def _run_with_timeout(fn, timeout_s: float) -> tuple[str, Any]:
    done = threading.Event()
    box: dict[str, Any] = {}

    def _target() -> None:
        try:
            box["value"] = fn()
            box["status"] = "ok"
        except Exception as exc:
            box["error"] = exc
            box["status"] = "error"
        finally:
            done.set()

    t = threading.Thread(target=_target, daemon=True)
    t.start()
    if not done.wait(timeout=timeout_s):
        return "timeout", None
    if box.get("status") == "ok":
        return "ok", box["value"]
    return "error", box.get("error")


def check_before_start(
    store,
    org_id: str,
    trigger_class: str,
    principal: Any = None,
    *,
    investigation_id: str | None = None,
    trigger_source: str | None = None,
    starter_id: str | None = None,
    worker_id: str | None = None,
    parent_investigation_id: str | None = None,
    timeout_ms: int | None = None,
    at: datetime | None = None,
    reserve: bool = True,
    unit_id: str | None = None,
) -> LimitCheckResult:
    """Check org and owner limits before starting a new investigation.

    Returns a LimitCheckResult with decision:
    - 'allow': headroom is available (and unit + counters are reserved atomically when reserve=True).
    - 'refuse': org or owner limit has no headroom; includes reason, scope, window, and resets_at.
    - 'unavailable': limit store raised or timed out past `timeout_ms` (default 500 ms); fail-open.

    Follow-ups (`parent_investigation_id` is not None) skip the check and return allow(reserved=False).
    """
    if parent_investigation_id is not None:
        return LimitCheckResult.allow(trigger_class=trigger_class, state="followup_skipped", reserved=False)

    # Validate inputs before entering fail-open so invalid trigger classes or excluded
    # Enterprise principals (service accounts) fail fast with ValueError.
    resolved_starter, resolved_worker = resolve_owner_ids(
        trigger_class,
        principal,
        starter_id=starter_id,
        worker_id=worker_id,
    )
    if trigger_source is not None and trigger_source not in metering.TRIGGER_SOURCES:
        raise ValueError(f"invalid trigger_source: {trigger_source!r}")

    if store is None:
        return LimitCheckResult.unavailable(trigger_class=trigger_class, error="limit store unavailable")

    effective_timeout_ms = default_timeout_ms() if timeout_ms is None else int(timeout_ms)
    timeout_s = max(0.001, effective_timeout_ms / 1000.0)
    utc_at = _ensure_utc(at)
    scopes = store_limits.scopes_for_unit(
        org_id,
        trigger_class,
        starter_id=resolved_starter,
        worker_id=resolved_worker,
    )

    def _work() -> LimitCheckResult:
        if getattr(store, "is_memory", False):
            return _check_and_reserve_memory(
                store,
                org_id,
                trigger_class,
                scopes,
                investigation_id=investigation_id,
                trigger_source=trigger_source,
                starter_id=resolved_starter,
                unit_id=unit_id,
                at=utc_at,
                reserve=reserve,
            )
        return _check_and_reserve_postgres(
            store,
            org_id,
            trigger_class,
            scopes,
            investigation_id=investigation_id,
            trigger_source=trigger_source,
            starter_id=resolved_starter,
            unit_id=unit_id,
            at=utc_at,
            reserve=reserve,
            timeout_ms=effective_timeout_ms,
        )

    status, payload = _run_with_timeout(_work, timeout_s)
    if status == "ok":
        return payload
    if status == "timeout":
        return LimitCheckResult.unavailable(
            trigger_class=trigger_class,
            error=f"limit check timed out after {effective_timeout_ms} ms",
        )
    err_text = M.redact(str(payload or "limit store error"))[:300]
    return LimitCheckResult.unavailable(
        trigger_class=trigger_class,
        error=err_text,
    )


def format_refusal_text(result: LimitCheckResult) -> str:
    """Short human-readable refusal text naming scope, window, and reset time."""
    scope_label = {
        "org": "Organization",
        "member": "Your",
        "worker": "Worker",
    }.get(result.scope or "", "Usage")
    window_label = "daily" if result.window == "day" else "monthly" if result.window == "month" else "usage"
    cls_label = f" {result.trigger_class}" if result.trigger_class else ""
    reset_str = to_iso(result.resets_at, timespec="seconds") if result.resets_at is not None else None
    reset_part = f" Resets at {reset_str}." if reset_str else ""
    if result.limit_value == 0:
        return (
            f"Cannot start a new investigation: {scope_label.lower()} {window_label}{cls_label} "
            f"limit is set to 0.{reset_part}"
        )
    if result.limit_value is not None and result.used is not None:
        return (
            f"Cannot start a new investigation: {scope_label.lower()} {window_label}{cls_label} "
            f"limit reached ({result.used}/{result.limit_value}).{reset_part}"
        )
    return (
        f"Cannot start a new investigation: {scope_label.lower()} {window_label}{cls_label} "
        f"limit reached.{reset_part}"
    )


def record_limit_outcome_event(
    store,
    org_id: str,
    result: LimitCheckResult,
    *,
    incident_id: str = "",
    investigation_id: str | None = None,
    trigger_source: str | None = None,
    starter_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Write `investigation_refused` or `limit_check_unavailable` event when applicable."""
    if result.allowed:
        return None
    base: dict[str, Any] = {
        "trigger_class": result.trigger_class,
        "trigger_source": trigger_source,
        "starter_id": starter_id,
    }
    if extra:
        base.update(extra)
    if result.refused:
        base.update({
            "reason": result.reason,
            "scope": result.scope,
            "scope_id": result.scope_id,
            "window": result.window,
            "resets_at": to_iso(result.resets_at, timespec="milliseconds"),
            "limit_value": result.limit_value,
            "used": result.used,
            "state": result.state,
        })
        return store_events.append_event(
            store,
            org_id,
            incident_id=incident_id,
            type_="investigation_refused",
            data=base,
            investigation_id=investigation_id,
        )
    base["error"] = result.error
    try:
        return store_events.append_event(
            store,
            org_id,
            incident_id=incident_id,
            type_="limit_check_unavailable",
            data=base,
            investigation_id=investigation_id,
        )
    except Exception:
        return None


def check_before_api_start(
    store,
    org_id: str,
    trigger_class: str,
    principal: Any = None,
    *,
    event_store=None,
    investigation_id: str | None = None,
    trigger_source: str | None = None,
    parent_investigation_id: str | None = None,
    timeout_ms: int | None = None,
    at: datetime | None = None,
    reserve: bool = True,
) -> LimitCheckResult:
    """Pre-start limit check entry point for API and MCP investigation starts (M11).

    Checks and reserves atomically, logs `investigation_refused` or
    `limit_check_unavailable`, and returns the LimitCheckResult.
    """
    starter_id, worker_id = resolve_owner_ids(trigger_class, principal)
    result = check_before_start(
        store,
        org_id,
        trigger_class,
        principal,
        investigation_id=investigation_id,
        trigger_source=trigger_source,
        starter_id=starter_id,
        worker_id=worker_id,
        parent_investigation_id=parent_investigation_id,
        timeout_ms=timeout_ms,
        at=at,
        reserve=reserve,
    )
    target_event_store = event_store if event_store is not None else store
    if target_event_store is not None and not result.allowed:
        record_limit_outcome_event(
            target_event_store,
            org_id,
            result,
            incident_id="",
            investigation_id=investigation_id,
            trigger_source=trigger_source,
            starter_id=starter_id,
        )
    return result


ROUTE_ANALYZE = "analyze"
ROUTE_ESCALATE = "escalate"
ESCALATE_REASON_LIMIT_REACHED = "limit_reached"


@dataclass(frozen=True)
class AnalysisRoute:
    """Cap routing outcome for an incoming trigger: 'analyze' or 'escalate' (M12-07)."""

    action: str
    reason: str | None = None
    limit_result: LimitCheckResult | None = None
    headroom: store_limits.HeadroomResult | store_limits.WindowHeadroom | None = None

    @property
    def is_analyze(self) -> bool:
        return self.action == ROUTE_ANALYZE

    @property
    def is_escalate(self) -> bool:
        return self.action == ROUTE_ESCALATE

    @classmethod
    def analyze(
        cls,
        *,
        limit_result: LimitCheckResult | None = None,
        headroom: store_limits.HeadroomResult | store_limits.WindowHeadroom | None = None,
    ) -> AnalysisRoute:
        return cls(
            action=ROUTE_ANALYZE,
            reason=None,
            limit_result=limit_result,
            headroom=headroom,
        )

    @classmethod
    def escalate(
        cls,
        *,
        reason: str = ESCALATE_REASON_LIMIT_REACHED,
        limit_result: LimitCheckResult | None = None,
        headroom: store_limits.HeadroomResult | store_limits.WindowHeadroom | None = None,
    ) -> AnalysisRoute:
        return cls(
            action=ROUTE_ESCALATE,
            reason=reason,
            limit_result=limit_result,
            headroom=headroom,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "reason": self.reason,
            "limit_result": self.limit_result.to_dict() if self.limit_result is not None else None,
            "headroom": self.headroom.to_dict() if self.headroom is not None else None,
        }


def _trigger_field(trigger: Any, name: str, default: Any = None) -> Any:
    if isinstance(trigger, dict):
        return trigger.get(name, default)
    return getattr(trigger, name, default)


def analysis_route(
    trigger: Any,
    *,
    store=None,
    org_id: str | None = None,
    at: datetime | None = None,
    timeout_ms: int | None = None,
    reserve: bool = False,
) -> AnalysisRoute:
    """Decide whether a trigger runs automated analysis or escalates to paging (M12-07).

    Returns `AnalysisRoute.analyze(...)` when analysis should run, or
    `AnalysisRoute.escalate(reason='limit_reached', ...)` when the automated
    class has no headroom. On limit-store errors or timeouts (fail-open),
    returns `analyze`.
    """
    if isinstance(trigger, LimitCheckResult):
        t_class = trigger.trigger_class or "auto"
        if t_class == "auto" and trigger.refused:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED, limit_result=trigger)
        return AnalysisRoute.analyze(limit_result=trigger)

    if isinstance(trigger, (store_limits.HeadroomResult, store_limits.WindowHeadroom)):
        if not trigger.headroom:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED, headroom=trigger)
        return AnalysisRoute.analyze(headroom=trigger)

    trigger_class = _trigger_field(trigger, "trigger_class")
    if trigger_class is None:
        trigger_source = _trigger_field(trigger, "trigger_source")
        if trigger_source in ("alert", None):
            trigger_class = "auto"
        else:
            trigger_class = metering.classify_trigger(str(trigger_source), _trigger_field(trigger, "principal"))

    decision = _trigger_field(trigger, "decision") or _trigger_field(trigger, "limit_result")
    headroom = _trigger_field(trigger, "headroom")

    if trigger_class != "auto":
        return AnalysisRoute.analyze(
            limit_result=decision if isinstance(decision, LimitCheckResult) else None,
            headroom=headroom if isinstance(headroom, (store_limits.HeadroomResult, store_limits.WindowHeadroom)) else None,
        )

    if isinstance(decision, LimitCheckResult):
        if decision.refused:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED, limit_result=decision)
        return AnalysisRoute.analyze(limit_result=decision)

    if isinstance(headroom, (store_limits.HeadroomResult, store_limits.WindowHeadroom)):
        if not headroom.headroom:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED, headroom=headroom)
        return AnalysisRoute.analyze(headroom=headroom)

    if isinstance(headroom, bool):
        if not headroom:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED)
        return AnalysisRoute.analyze()

    eff_store = store if store is not None else _trigger_field(trigger, "store")
    eff_org_id = org_id if org_id is not None else _trigger_field(trigger, "org_id")
    if eff_store is not None and eff_org_id is not None:
        eff_at = at if at is not None else _trigger_field(trigger, "at")
        eff_timeout = timeout_ms if timeout_ms is not None else _trigger_field(trigger, "timeout_ms")
        check = check_before_start(
            eff_store,
            str(eff_org_id),
            "auto",
            None,
            investigation_id=_trigger_field(trigger, "investigation_id"),
            trigger_source=_trigger_field(trigger, "trigger_source", "alert"),
            timeout_ms=eff_timeout,
            at=eff_at,
            reserve=reserve,
        )
        if check.refused:
            return AnalysisRoute.escalate(reason=ESCALATE_REASON_LIMIT_REACHED, limit_result=check)
        return AnalysisRoute.analyze(limit_result=check)

    return AnalysisRoute.analyze()


def format_escalation_text(
    result: LimitCheckResult | None = None,
    *,
    reason: str = ESCALATE_REASON_LIMIT_REACHED,
) -> str:
    """Short escalation line for Slack when automated analysis is skipped at a cap."""
    if result is not None:
        detail = format_refusal_text(result)
        return f"Escalating to on-call without automated analysis ({reason}). {detail}"
    return f"Escalating to on-call without automated analysis ({reason})."


def escalate(
    *,
    channel_id: str,
    reason: str = ESCALATE_REASON_LIMIT_REACHED,
    limit_result: LimitCheckResult | None = None,
    post_fn: Callable[[str, tuple[str, list]], Any] | None = None,
    events=None,
    store=None,
    org_id: str | None = None,
    investigation_id: str | None = None,
    trigger_source: str | None = None,
    adapter: Any = None,
    page_id: str | None = None,
) -> dict[str, Any]:
    """Run escalation when automated analysis is skipped (M12-07).

    Until M08 ships the paging adapters, posts the escalation line in Slack and
    writes an `escalation_triggered` event. When `adapter` is provided (M08-08
    `PagingAdapter`), delegates to `adapter.escalate(page_id, reason)` as well.
    """
    text = format_escalation_text(limit_result, reason=reason)
    adapter_name = "slack_stub"
    adapter_result = None

    if adapter is not None and hasattr(adapter, "escalate"):
        adapter_name = getattr(adapter, "name", type(adapter).__name__)
        adapter_result = adapter.escalate(page_id or channel_id, reason)
    elif post_fn is not None:
        try:
            post_fn(channel_id, M.limit_refused_message(text))
        except Exception as exc:
            print(f"could not post escalation message: {M.redact(exc)}", flush=True)

    payload: dict[str, Any] = {
        "reason": reason,
        "trigger_class": limit_result.trigger_class if limit_result is not None else "auto",
        "trigger_source": trigger_source or "alert",
        "adapter": adapter_name,
        "scope": limit_result.scope if limit_result is not None else None,
        "scope_id": limit_result.scope_id if limit_result is not None else None,
        "window": limit_result.window if limit_result is not None else None,
        "resets_at": limit_result.to_dict()["resets_at"] if limit_result is not None else None,
        "limit_value": limit_result.limit_value if limit_result is not None else None,
        "used": limit_result.used if limit_result is not None else None,
    }
    ev = None
    if events is not None:
        ev = events.add(
            channel_id,
            "escalation_triggered",
            payload,
            investigation_id=investigation_id,
        )
    elif store is not None and org_id is not None:
        ev = store_events.append_event(
            store,
            org_id,
            incident_id=channel_id,
            type_="escalation_triggered",
            data=payload,
            investigation_id=investigation_id,
        )

    return {
        "escalated": True,
        "reason": reason,
        "adapter": adapter_name,
        "adapter_result": adapter_result,
        "channel_id": channel_id,
        "text": text,
        "event": ev,
    }


__all__ = [
    "AnalysisRoute",
    "DEFAULT_LIMIT_READ_TIMEOUT_MS",
    "ESCALATE_REASON_LIMIT_REACHED",
    "LimitCheckResult",
    "ROUTE_ANALYZE",
    "ROUTE_ESCALATE",
    "analysis_route",
    "check_before_api_start",
    "check_before_start",
    "default_timeout_ms",
    "escalate",
    "format_escalation_text",
    "format_refusal_text",
    "record_limit_outcome_event",
    "resolve_owner_ids",
]
