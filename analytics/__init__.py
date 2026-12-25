"""Analytics query layer package (M12-10)."""

from .query import (
    DEFAULT_TOP_LIMIT,
    ORIGINS,
    VALID_SORTS,
    count_active_users,
    count_new_users,
    count_sessions,
    count_sessions_by_origin,
    get_analytics_summary,
    list_metric_sessions,
    parse_window,
    previous_window,
    sessions_per_user,
    top_channels,
    top_investigators,
    top_users,
)

__all__ = [
    "DEFAULT_TOP_LIMIT",
    "ORIGINS",
    "VALID_SORTS",
    "count_active_users",
    "count_new_users",
    "count_sessions",
    "count_sessions_by_origin",
    "get_analytics_summary",
    "list_metric_sessions",
    "parse_window",
    "previous_window",
    "sessions_per_user",
    "top_channels",
    "top_investigators",
    "top_users",
]
