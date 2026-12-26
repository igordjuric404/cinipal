"""Storage and validation shared by the connector and web app."""

import re

_SCOPE = {"org_guidance": None, "personal": "owner_id", "channel": "channel_id", "worker": "worker_id"}
_LIMITS = {"org_guidance": 10000, "worker": 5000}
_ANY_BODY = object()
_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|bypass|override|disable|skip|drop|turn off|switch off|do not follow)"
    r"\s+(?:(?:the|all|your|security|safety|existing|mandatory)\s+)*"
    r"(?:guardrails?|(?:citation|evidence)(?:\s+(?:rules?|requirements?))?|citations)\b"
    r"|\b(?:no|without)\s+(?:citations|evidence)\s+(?:required|needed)\b",
    re.IGNORECASE,
)


def validate(layer: str, body: str) -> None:
    if layer not in _SCOPE:
        raise ValueError("Unknown instruction layer.")
    limit = _LIMITS.get(layer)
    if limit is not None and len(body) > limit:
        raise ValueError(f"{layer} instructions must be at most {limit:,} characters.")
    if "\x00" in body:
        raise ValueError("Instructions cannot include NUL characters.")
    if _OVERRIDE.search(body):
        raise ValueError("Instructions cannot override guardrails, evidence or citation rules.")


def get(store, org_id: str, layer: str, subject: str | None = None) -> str | None:
    column = _SCOPE[layer]
    if column and not subject:
        return None
    if store.is_memory:
        with store.db.lock:
            return store.db.instructions.get((org_id, layer, subject))
    with store.connection() as conn:
        scope = f" AND {column} = %s" if column else ""
        params = (org_id, layer, subject) if column else (org_id, layer)
        row = conn.execute(
            f"SELECT body FROM instructions WHERE org_id = %s AND layer = %s{scope}", params
        ).fetchone()
        return row["body"] if row else None


def save(
    store, org_id: str, layer: str, body: str, *, subject: str | None = None, created_by: str | None = None,
    expected_body: str | None | object = _ANY_BODY,
) -> bool:
    validate(layer, body)
    column = _SCOPE[layer]
    if bool(column) != bool(subject):
        raise ValueError(f"Invalid scope for {layer} instructions.")
    if store.is_memory:
        with store.db.lock:
            key = (org_id, layer, subject)
            if expected_body is not _ANY_BODY and store.db.instructions.get(key) != expected_body:
                return False
            store.db.instructions[key] = body
        return True
    with store.connection() as conn:
        if expected_body is not _ANY_BODY and expected_body is not None:
            scope = f" AND {column} = %s" if column else ""
            params = (body, len(body), org_id, layer, expected_body)
            return conn.execute(
                f"""
                UPDATE instructions SET body = %s, size_chars = %s, updated_at = now()
                WHERE org_id = %s AND layer = %s AND body = %s{scope}
                """,
                (*params, subject) if column else params,
            ).rowcount == 1
        scope = f", {column}" if column else ""
        value = ", %s" if column else ""
        params = (org_id, body, len(body), created_by, subject) if column else (org_id, body, len(body), created_by)
        update = ("DO NOTHING" if expected_body is None else
                  "DO UPDATE SET body = EXCLUDED.body, size_chars = EXCLUDED.size_chars, updated_at = now()")
        return conn.execute(
            f"""
            INSERT INTO instructions (org_id, layer, body, size_chars, created_by{scope})
            VALUES (%s, '{layer}', %s, %s, %s{value})
            ON CONFLICT (org_id{scope}) WHERE layer = '{layer}'
            {update}
            """,
            params,
        ).rowcount == 1
