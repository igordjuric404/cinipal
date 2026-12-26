"""Dollar spend limits and durable review at investigation turn boundaries."""

from decimal import Decimal

from .store.db import now_utc


def _cap(value):
    if value is None:
        return None
    try:
        amount = Decimal(str(value))
    except ArithmeticError as exc:
        raise ValueError("Spend caps must be non-negative dollar amounts.") from exc
    if not amount.is_finite() or amount < 0:
        raise ValueError("Spend caps must be non-negative dollar amounts.")
    return amount


def set_caps(store, org_id, *, spend_cap_run=None, spend_cap_org=None):
    run, org = _cap(spend_cap_run), _cap(spend_cap_org)
    row = {"spend_cap_run": run, "spend_cap_org": org}
    if store.is_memory:
        with store.db.lock:
            store.db.spend_limits[org_id] = row
    else:
        with store.connection() as conn:
            conn.execute(
                """INSERT INTO spend_limits (org_id, spend_cap_run, spend_cap_org) VALUES (%s, %s, %s)
                   ON CONFLICT (org_id) DO UPDATE SET spend_cap_run = EXCLUDED.spend_cap_run,
                                                    spend_cap_org = EXCLUDED.spend_cap_org""", (org_id, run, org),
            )
    return row


def get_caps(store, org_id):
    if store.is_memory:
        with store.db.lock:
            return dict(store.db.spend_limits.get(org_id, {}))
    with store.connection() as conn:
        return conn.execute("SELECT * FROM spend_limits WHERE org_id = %s", (org_id,)).fetchone() or {}


def _spent(store, org_id, *, investigation_id=None, since=None):
    if store.is_memory:
        with store.db.lock:
            return sum((Decimal(str(row["cost_usd"])) for row in store.db.usage_events.values()
                        if row["org_id"] == org_id and row["cost_usd"] is not None
                        and (investigation_id is None or row["investigation_id"] == investigation_id)
                        and (since is None or row["created_at"] >= since)), Decimal(0))
    with store.connection() as conn:
        return conn.execute(
            """SELECT COALESCE(SUM(cost_usd), 0) AS cost FROM usage_events WHERE org_id = %s
               AND (%s::uuid IS NULL OR investigation_id = %s::uuid)
               AND (%s::timestamptz IS NULL OR created_at >= %s)""",
            (org_id, investigation_id, investigation_id, since, since),
        ).fetchone()["cost"]


def org_limit_reached(store, org_id, *, clock=now_utc):
    cap = get_caps(store, org_id).get("spend_cap_org")
    if cap is None:
        return False
    start = clock().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return _spent(store, org_id, since=start) >= cap


def review_at_boundary(store, org_id, investigation_id):
    """Return (state, newly_paused). Existing approvals apply to the rest of this run."""
    key = (org_id, investigation_id)
    cap = get_caps(store, org_id).get("spend_cap_run")
    if store.is_memory:
        with store.db.lock:
            row = store.db.spend_reviews.get(key)
        if row:
            return row["state"], False
    else:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT state FROM spend_reviews WHERE org_id = %s AND investigation_id = %s", key,
            ).fetchone()
        if row:
            return row["state"], False
    if cap is None:
        return "ready", False
    used = _spent(store, org_id, investigation_id=investigation_id)
    if used < cap:
        return "ready", False
    if store.is_memory:
        with store.db.lock:
            row = {"state": "pending", "spend_usd": used, "decided_by": None}
            current = store.db.spend_reviews.setdefault(key, row)
            return current["state"], current is row
    with store.connection() as conn:
        inserted = conn.execute(
            """INSERT INTO spend_reviews (org_id, investigation_id, state, spend_usd)
               VALUES (%s, %s, 'pending', %s) ON CONFLICT DO NOTHING RETURNING state""", (*key, used),
        ).fetchone()
        if inserted:
            return "pending", True
        row = conn.execute(
            "SELECT state FROM spend_reviews WHERE org_id = %s AND investigation_id = %s", key,
        ).fetchone()
        return row["state"], False


def decide_review(store, org_id, investigation_id, *, approve, actor_id):
    state = "approved" if approve else "rejected"
    if store.is_memory:
        with store.db.lock:
            row = store.db.spend_reviews.get((org_id, investigation_id))
            if row is None or row["state"] != "pending":
                return False
            row.update(state=state, decided_by=actor_id)
            return True
    with store.connection() as conn:
        return conn.execute(
            """UPDATE spend_reviews SET state = %s, decided_by = %s
               WHERE org_id = %s AND investigation_id = %s AND state = 'pending'""",
            (state, actor_id, org_id, investigation_id),
        ).rowcount == 1
