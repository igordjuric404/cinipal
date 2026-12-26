"""Primary on-call setup: connection test first, then one Investigate-only filter (VIS-160)."""

from __future__ import annotations

from typing import Any

from ..store import paging as store_paging
from .adapter import ConnectionTestResult, PagingAdapter

SETUP_FILTER_NAME = "Primary on-call"
SETUP_FILTER_LEVEL = "investigate"


class SetupError(RuntimeError):
    """Setup stopped because the paging-tool connection test failed."""

    def __init__(self, result: ConnectionTestResult):
        super().__init__(result.detail or "paging connection test failed")
        self.result = result


def run_setup(
    adapter: PagingAdapter,
    *,
    store,
    org_id: str,
    filter_store,
    alert_connection_id: str,
    actor_id: str | None = None,
    provider: str | None = None,
    token_ref: str | None = None,
    base_url: str = "",
    service_id: str | None = None,
) -> dict[str, Any]:
    """Test the paging tool, then create one Investigate filter. Never creates Handle pages."""
    store_paging.upsert_connection(
        store,
        org_id,
        provider=provider or adapter.provider,
        token_ref=token_ref,
        base_url=base_url,
        service_id=service_id,
        alert_connection_id=alert_connection_id,
    )
    result = adapter.test_connection()
    store_paging.record_test(store, org_id, ok=result.ok)
    if not result.ok:
        raise SetupError(result)
    filt = filter_store.create_filter(
        org_id,
        connection_id=alert_connection_id,
        name=SETUP_FILTER_NAME,
        conditions={"name": "*"},
        level=SETUP_FILTER_LEVEL,
        created_by=actor_id,
    )
    if getattr(filt, "level", None) != SETUP_FILTER_LEVEL:
        raise RuntimeError("setup must create an Investigate filter")
    existing = filter_store.list_filters(org_id, alert_connection_id)
    if any(getattr(row, "level", None) == "handle_pages" for row in existing):
        raise RuntimeError("setup must not create a Handle pages filter")
    return {
        "connection": store_paging.get_connection(store, org_id),
        "filter": filt,
        "test": result,
    }
