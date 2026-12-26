"""Connection-service adapter for the read-only CloudWatch alarm poller."""

from .base import ConfigValidationError, ConnectorPlugin, HealthResult


class AwsAlarmPlugin(ConnectorPlugin):
    plugin_id = "aws"
    intake = ("cloudwatch",)
    failed_health_status = "unhealthy"
    config_schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["account_id", "read_role_arn", "external_id", "region", "environment"],
        "properties": {
            "account_id": {"type": "string", "pattern": r"^\d{12}$"},
            "read_role_arn": {"type": "string", "minLength": 20},
            "external_id": {"type": "string", "minLength": 8},
            "region": {"type": "string", "minLength": 2},
            "environment": {"type": "string", "minLength": 1},
        },
    }

    def __init__(self, org_id=None):
        self.org_id = org_id

    def for_connection(self, connections, org_id, connection_id=None):
        return AwsAlarmPlugin(org_id)

    def check_config(self, config):
        from control.connectors.aws_connection import AwsConfigError, external_id_for_org, validate_config

        try:
            validated = validate_config(dict(config))
            if validated["external_id"] != external_id_for_org(self.org_id):
                raise AwsConfigError("The External ID must match the organization.")
            if validated["read_role_arn"].split(":")[4] != validated["account_id"]:
                raise AwsConfigError("The role ARN must belong to the configured AWS account.")
        except AwsConfigError as exc:
            raise ConfigValidationError(str(exc)) from exc

    def health(self, config, secrets):
        from control.ingest.cloudwatch import DescribeAlarmsReader

        self.check_config(config)
        if secrets:
            return HealthResult(False, "Use workload credentials and an IAM role for CloudWatch.")
        DescribeAlarmsReader(config).probe()
        return HealthResult(True, "CloudWatch DescribeAlarms succeeded.")

    def tools(self):
        return []
