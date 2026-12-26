"""CloudWatch alarm state-transition mapper and DescribeAlarms read connector (M05-05).

The mapper accepts both `DescribeAlarms` alarm dictionaries (including boto3's camel-case
fields and datetimes) and EventBridge `CloudWatch Alarm State Change` events. Only ALARM
and OK transitions become alerts; INSUFFICIENT_DATA is intentionally ignored.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Iterable, Mapping

from .alerts import NormalizedAlert, redact_raw_payload
from .normalize import json_safe, parse_time_value

CLOUDWATCH_DISABLED_MESSAGE = (
    "CloudWatch ingestion is disabled because the AWS connector is not connected."
)
AWS_CONNECTOR_PLUGINS = frozenset({"aws"})
STATE_ACTIONS = {"ALARM": "fire", "OK": "resolve"}


def _first(mapping: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in mapping and mapping[name] is not None:
            return mapping[name]
    lowered = {str(k).lower(): v for k, v in mapping.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None:
            return value
    return None


def _dimensions(value: Any) -> dict[str, str]:
    if isinstance(value, Mapping):
        return {str(k): str(v) for k, v in value.items()}
    if isinstance(value, list):
        out: dict[str, str] = {}
        for item in value:
            if isinstance(item, Mapping) and item.get("Name") is not None:
                out[str(item["Name"])] = str(item.get("Value") or "")
        return out
    return {}


def cloudwatch_transition_from_alarm(alarm: Mapping[str, Any], *, outer_time: Any = None) -> NormalizedAlert | None:
    """Map one CloudWatch alarm state representation to a normalized alert, or ignore it."""
    if not isinstance(alarm, Mapping):
        return None

    state_obj = _first(alarm, "state", "State")
    state_mapping = state_obj if isinstance(state_obj, Mapping) else {}
    raw_state = _first(
        alarm,
        "NewStateValue",
        "newStateValue",
        "StateValue",
        "stateValue",
    )
    if raw_state is None:
        raw_state = _first(state_mapping, "value", "Value") if state_mapping else None
    state = str(raw_state or "").strip().upper()
    action = STATE_ACTIONS.get(state)
    if action is None:
        # INSUFFICIENT_DATA and unknown states are observations, not alert lifecycle events.
        return None

    timestamp = _first(
        alarm,
        "StateChangeTime",
        "stateChangeTime",
        "StateUpdatedTimestamp",
        "stateUpdatedTimestamp",
        "StateUpdatedTime",
        "timestamp",
        "time",
    )
    if timestamp is None and state_mapping:
        timestamp = _first(state_mapping, "timestamp", "Timestamp")
    if timestamp is None:
        timestamp = outer_time
    alert_time = parse_time_value(timestamp)
    if alert_time is None:
        return None

    alarm_name = str(
        _first(alarm, "AlarmName", "alarmName", "alarm_name", "name")
        or ""
    ).strip()
    if not alarm_name:
        return None

    dimensions = _dimensions(_first(alarm, "Dimensions", "dimensions") or {})
    config = _first(alarm, "configuration", "Configuration")
    if not dimensions and isinstance(config, Mapping):
        metrics = config.get("metrics")
        if isinstance(metrics, list) and metrics:
            metric_stat = metrics[0].get("metricStat", {}) if isinstance(metrics[0], Mapping) else {}
            metric = metric_stat.get("metric", {}) if isinstance(metric_stat, Mapping) else {}
            dimensions = _dimensions(metric.get("dimensions") or {})

    service = (
        dimensions.get("ServiceName")
        or dimensions.get("Service")
        or dimensions.get("service")
        or "unknown"
    )
    region = str(_first(alarm, "Region", "region") or "").strip()
    event_id = str(_first(alarm, "id", "EventId", "event_id") or "").strip()
    source_id = event_id or f"cloudwatch:{alarm_name}:{action}:{alert_time.isoformat()}"

    labels: dict[str, Any] = {
        "alertname": alarm_name,
        "alarm_name": alarm_name,
        "service": service,
        "source": "cloudwatch",
        "severity": "critical" if action == "fire" else "info",
    }
    if region:
        labels["region"] = region
    for key, value in dimensions.items():
        labels.setdefault(f"dimension_{key}", value)

    reason = _first(state_mapping, "reason", "Reason") if state_mapping else None
    if reason is None:
        reason = _first(alarm, "StateReason", "stateReason", "NewStateReason")
    annotations: dict[str, Any] = {
        "summary": f"CloudWatch alarm {alarm_name} entered {state}",
    }
    if reason:
        annotations["state_reason"] = str(reason)
    description = _first(alarm, "AlarmDescription", "alarmDescription")
    if description:
        annotations["description"] = str(description)

    return NormalizedAlert(
        source_id=source_id,
        fingerprint=f"cloudwatch:{alarm_name}",
        action=action,
        alert_time=alert_time,
        labels=labels,
        annotations=annotations,
        raw=redact_raw_payload(json_safe(dict(alarm))),
    )


def cloudwatch_transitions_from_payload(payload: Mapping[str, Any]) -> list[NormalizedAlert]:
    """Extract all alarm transitions from a DescribeAlarms response or EventBridge event."""
    if not isinstance(payload, Mapping):
        return []

    alarms: Iterable[Any]
    if isinstance(payload.get("MetricAlarms"), list):
        alarms = payload["MetricAlarms"]
    elif isinstance(payload.get("alarms"), list):
        alarms = payload["alarms"]
    elif isinstance(payload.get("detail"), Mapping):
        detail = dict(payload["detail"])
        detail.setdefault("id", payload.get("id"))
        detail.setdefault("region", payload.get("region"))
        alarms = [detail]
    else:
        alarms = [payload]

    outer_time = payload.get("time") if isinstance(payload, Mapping) else None
    out: list[NormalizedAlert] = []
    for alarm in alarms:
        item = cloudwatch_transition_from_alarm(alarm, outer_time=outer_time)
        if item is not None:
            out.append(item)
    return out


def aws_connector_connected(connection_store: Any, org_id: str) -> bool:
    """Whether the org has a healthy AWS read connection suitable for CloudWatch polling."""
    if connection_store is None or not hasattr(connection_store, "list_connections"):
        return False
    try:
        rows = connection_store.list_connections(org_id)
    except Exception:
        return False
    for row in rows:
        plugin = str(getattr(row, "plugin", "") or "").lower()
        status = str(getattr(row, "status", "") or "").lower()
        disabled_at = getattr(row, "disabled_at", None)
        if plugin in AWS_CONNECTOR_PLUGINS and status == "healthy" and disabled_at is None:
            return True
    return False


class DescribeAlarmsReader:
    """Read-only `cloudwatch_describe_alarms` connector backed by STS-assumed credentials.

    boto3 is imported lazily and the client factory is injectable, so unit tests never
    need network access or AWS credentials.
    """

    tool_name = "cloudwatch_describe_alarms"

    def __init__(
        self,
        aws_config: Mapping[str, Any],
        *,
        boto3_client_factory: Callable[..., Any] | None = None,
        sts_client: Any | None = None,
    ) -> None:
        from control.connectors.aws_connection import AwsReadConnector, AwsToolSpec

        self.aws = AwsReadConnector(dict(aws_config), sts_client=sts_client)
        self._client_factory = boto3_client_factory
        self._tool_spec = AwsToolSpec(
            name=self.tool_name,
            description="Read CloudWatch alarm state through the AWS read role.",
        )

    def tools(self) -> list[Any]:
        return [self._tool_spec]

    def _client(self, creds: Mapping[str, Any]) -> Any:
        kwargs = {
            "region_name": self.aws.config["region"],
            "aws_access_key_id": creds.get("AccessKeyId"),
            "aws_secret_access_key": creds.get("SecretAccessKey"),
            "aws_session_token": creds.get("SessionToken"),
        }
        if self._client_factory is not None:
            return self._client_factory("cloudwatch", **kwargs)
        import boto3  # type: ignore[import-not-found]

        return boto3.client("cloudwatch", **kwargs)

    def probe(self) -> None:
        self.aws.run_with_read_session(
            lambda creds: self._client(creds).describe_alarms(MaxRecords=1),
            session_name="cinipal-connection-check",
        )

    def read(self, tool: str, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if tool != self.tool_name:
            raise ValueError(f"CloudWatch reader only exposes read tool {self.tool_name!r}")
        args = dict(arguments or {})

        def fetch(creds: Mapping[str, Any]) -> dict[str, Any]:
            client = self._client(creds)
            alarms: list[dict[str, Any]] = []
            token: str | None = None
            while True:
                params: dict[str, Any] = {}
                names = args.get("alarm_names") or args.get("AlarmNames")
                if isinstance(names, (list, tuple)) and names:
                    params["AlarmNames"] = [str(n) for n in names][:100]
                if token:
                    params["NextToken"] = token
                response = client.describe_alarms(**params)
                alarms.extend(json_safe(response.get("MetricAlarms") or []))
                alarms.extend(json_safe(response.get("CompositeAlarms") or []))
                token = response.get("NextToken")
                if not token:
                    break
            return {"MetricAlarms": alarms}

        return self.aws.run_with_read_session(fetch, session_name="cinipal-alert-poll")


def encode_cursor_time(value: Any) -> str | None:
    dt = parse_time_value(value)
    return dt.isoformat() if dt is not None else None


def response_to_json_text(payload: Mapping[str, Any]) -> str:
    return json.dumps(json_safe(dict(payload)), sort_keys=True, separators=(",", ":"))
