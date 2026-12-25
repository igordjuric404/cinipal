"""Built-in connector plugin lookup."""

from __future__ import annotations

from .base import ConnectorPlugin
from .orders_sync import OrdersSyncPlugin


class UnknownPluginError(ValueError):
    """The requested plugin id is not registered."""


def built_in_plugins() -> dict[str, ConnectorPlugin]:
    orders_sync = OrdersSyncPlugin()
    return {orders_sync.plugin_id: orders_sync}


def get_plugin(plugin_id: str, plugins: dict[str, ConnectorPlugin] | None = None) -> ConnectorPlugin:
    registry = plugins if plugins is not None else built_in_plugins()
    key = str(plugin_id or "").strip()
    try:
        return registry[key]
    except KeyError as exc:
        raise UnknownPluginError(f"unknown connection plugin: {key or '<empty>'}") from exc
