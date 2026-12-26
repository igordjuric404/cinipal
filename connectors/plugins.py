"""Built-in connector plugin lookup."""

from __future__ import annotations

from collections.abc import Mapping

from .aws import AwsAlarmPlugin
from .base import ConfigValidationError, ConnectorPlugin, ToolDef, validate_json_schema
from .mcp import McpPlugin
from .orders_sync import OrdersSyncPlugin
from .telemetry import LokiPlugin, PrometheusPlugin


class UnknownPluginError(ValueError):
    """The requested plugin id is not registered."""


def built_in_plugins() -> dict[str, ConnectorPlugin]:
    return register_plugins({plugin.plugin_id: plugin for plugin in (
        OrdersSyncPlugin(), LokiPlugin(), PrometheusPlugin(), McpPlugin(), AwsAlarmPlugin(),
    )})


def test_query_definition(plugin: ConnectorPlugin) -> tuple[ToolDef, dict] | None:
    query = plugin.test_query()
    if query is None:
        return None
    name, arguments = query
    matches = [tool for tool in plugin.tools() if tool.name == name]
    if len(matches) != 1 or matches[0].kind != "read":
        raise ConfigValidationError(f"{plugin.plugin_id} test query must name one declared read tool")
    if not isinstance(arguments, Mapping) or validate_json_schema(matches[0].input_schema, arguments):
        raise ConfigValidationError(f"{plugin.plugin_id} test query has invalid arguments")
    return matches[0], dict(arguments)


def register_plugins(plugins: Mapping[str, ConnectorPlugin]) -> dict[str, ConnectorPlugin]:
    for plugin in plugins.values():
        test_query_definition(plugin)
    return dict(plugins)


def get_plugin(plugin_id: str, plugins: dict[str, ConnectorPlugin] | None = None) -> ConnectorPlugin:
    registry = plugins if plugins is not None else built_in_plugins()
    key = str(plugin_id or "").strip()
    try:
        return registry[key]
    except KeyError as exc:
        raise UnknownPluginError(f"unknown connection plugin: {key or '<empty>'}") from exc
