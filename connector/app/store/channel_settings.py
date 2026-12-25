"""Repository functions for the channel_settings table (M15-03)."""

from .db import now_utc, to_iso

DEFAULT_PROACTIVE_POSTING = True
DEFAULT_PIN_SUMMARY = False


def default_settings(org_id: str, channel_id: str) -> dict:
    return {
        "org_id": str(org_id),
        "channel_id": channel_id,
        "proactive_posting": DEFAULT_PROACTIVE_POSTING,
        "pin_summary": DEFAULT_PIN_SUMMARY,
        "updated_by": None,
        "updated_at": None,
    }


def _norm_row(row: dict) -> dict:
    return {
        "org_id": str(row["org_id"]),
        "channel_id": row["channel_id"],
        "proactive_posting": bool(row["proactive_posting"]),
        "pin_summary": bool(row["pin_summary"]),
        "updated_by": row.get("updated_by"),
        "updated_at": to_iso(row["updated_at"]) if row.get("updated_at") is not None else None,
    }


def get_channel_settings(store, org_id: str, channel_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.channel_settings.get((org_id, channel_id))
            return _norm_row(row) if row is not None else None

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, channel_id, proactive_posting, pin_summary, updated_by, updated_at
            FROM channel_settings
            WHERE org_id = %s AND channel_id = %s
            """,
            (org_id, channel_id),
        ).fetchone()
    return _norm_row(row) if row is not None else None


def list_channel_settings(store, org_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return [
                _norm_row(row)
                for row in store.db.channel_settings.values()
                if row["org_id"] == org_id
            ]

    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT org_id, channel_id, proactive_posting, pin_summary, updated_by, updated_at
            FROM channel_settings
            WHERE org_id = %s
            ORDER BY channel_id ASC
            """,
            (org_id,),
        ).fetchall()
    return [_norm_row(row) for row in rows]


def upsert_channel_settings(
    store,
    org_id: str,
    channel_id: str,
    *,
    proactive_posting: bool | None = None,
    pin_summary: bool | None = None,
    updated_by: str | None = None,
) -> dict:
    """Create or update per-channel posting settings, keeping omitted fields unchanged."""
    ts = now_utc()
    if store.is_memory:
        with store.db.lock:
            key = (org_id, channel_id)
            existing = store.db.channel_settings.get(key)
            cur_proactive = (
                existing["proactive_posting"] if existing is not None else DEFAULT_PROACTIVE_POSTING
            )
            cur_pin = existing["pin_summary"] if existing is not None else DEFAULT_PIN_SUMMARY
            row = {
                "org_id": org_id,
                "channel_id": channel_id,
                "proactive_posting": cur_proactive if proactive_posting is None else bool(proactive_posting),
                "pin_summary": cur_pin if pin_summary is None else bool(pin_summary),
                "updated_by": updated_by if updated_by is not None else (existing or {}).get("updated_by"),
                "updated_at": ts,
            }
            store.db.channel_settings[key] = row
            return _norm_row(row)

    insert_proactive = DEFAULT_PROACTIVE_POSTING if proactive_posting is None else bool(proactive_posting)
    insert_pin = DEFAULT_PIN_SUMMARY if pin_summary is None else bool(pin_summary)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO channel_settings (
                org_id, channel_id, proactive_posting, pin_summary, updated_by, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, channel_id) DO UPDATE SET
                proactive_posting = COALESCE(%s, channel_settings.proactive_posting),
                pin_summary = COALESCE(%s, channel_settings.pin_summary),
                updated_by = COALESCE(%s, channel_settings.updated_by),
                updated_at = EXCLUDED.updated_at
            RETURNING org_id, channel_id, proactive_posting, pin_summary, updated_by, updated_at
            """,
            (
                org_id,
                channel_id,
                insert_proactive,
                insert_pin,
                updated_by,
                ts,
                proactive_posting,
                pin_summary,
                updated_by,
            ),
        ).fetchone()
    return _norm_row(row)
