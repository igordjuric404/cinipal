"""Pure matching and dispatch decisions for Slack channel intake."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from common.alert_filters import default_channel_pattern, wildcard_to_regex


@dataclass(frozen=True)
class IntakeRule:
    pattern: str
    channel_type: str
    action: str
    auto_deploy: bool
    id: str | None = None


def match_channel_pattern(pattern: str, channel_name: str) -> bool:
    """Match the whole name case-sensitively; only `*` (any run) and `?` (one char) are special."""
    return re.fullmatch(wildcard_to_regex(pattern), channel_name, flags=re.DOTALL) is not None


def default_intake_rule(prefix: str) -> IntakeRule:
    return IntakeRule(default_channel_pattern(prefix), "alert", "investigate", auto_deploy=True)


def match_intake_rule(
    name: str, rules: Iterable[IntakeRule], *, auto_deploy_only: bool = False,
) -> IntakeRule | None:
    for rule in rules:
        if (not auto_deploy_only or rule.auto_deploy) and match_channel_pattern(rule.pattern, name):
            return rule
    return None


def should_investigate(rule: IntakeRule) -> bool:
    return rule.channel_type == "alert" and rule.action == "investigate"
