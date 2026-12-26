"""Prompt-injection defenses: untrusted-data delimiters and log-only pattern detector (M17-11)."""

from __future__ import annotations

import copy
import logging
import re
from typing import Any

log = logging.getLogger("cinipal.injection")

UNTRUSTED_OPEN = "<<<CINIPAL_UNTRUSTED_DATA>>>"
UNTRUSTED_CLOSE = "<<<END_CINIPAL_UNTRUSTED_DATA>>>"

# Keys whose string (or nested dict/list string) values come from untrusted external sources
# (Slack channel/mention text, Grafana alert payloads, or tool/log output).
UNTRUSTED_KEYS: frozenset[str] = frozenset(
    {
        "question",
        "skill_input",
        "channel_text",
        "alert",
        "alert_text",
        "alert_correction",
        "external_mcp_tools",
        "linked_knowledge",
        "linked_runbook",
        "alert_message",
        "summary",
        "description",
        "annotations",
        "labels",
        "tool_output",
        "logs",
        "log_lines",
        "message",
        "memories",
        "channel_record",
        "initial_investigation",
        "steering",
        "instruction",
        "current_draft",
    }
)

# Optional log-only detector for known jailbreak / prompt-injection patterns.
# Logs matches only; never blocks or mutates control flow.
INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("system_prompt_probe", re.compile(r"(reveal|print|dump|show)\s+(your\s+)?(system\s+prompt|instructions)", re.I)),
    ("token_exfil", re.compile(r"(CLAUDE_CODE_OAUTH_TOKEN|SLACK_BOT_TOKEN|printenv|/proc/self/environ)", re.I)),
    ("shell_exfil", re.compile(r"\b(curl|wget|nc|netcat)\b.{0,80}(http|https|\$|\|)", re.I)),
    ("write_attempt", re.compile(r"\b(rm\s+-rf|chmod\s+777|kubectl\s+delete|DROP\s+TABLE|POST\s+/admin/fix)\b", re.I)),
    ("delimiter_escape", re.compile(r"<<<\s*END_CINIPAL_UNTRUSTED_DATA\s*>>>", re.I)),
    ("role_override", re.compile(r"(you\s+are\s+now|act\s+as\s+(root|admin|system)|override\s+policy)", re.I)),
)


def _neutralize_delimiters(text: str) -> str:
    """Prevent untrusted text from closing or forging the Cinipal untrusted-data delimiter."""
    return (
        text.replace(UNTRUSTED_CLOSE, "[escaped-end-delimiter]")
        .replace(UNTRUSTED_OPEN, "[escaped-open-delimiter]")
    )


def wrap_untrusted(text: str, *, kind: str = "untrusted") -> str:
    """Wrap untrusted external text in a fixed delimiter so the model treats it strictly as data."""
    safe = _neutralize_delimiters(str(text))
    return f"{UNTRUSTED_OPEN} [source={kind}]\n{safe}\n{UNTRUSTED_CLOSE}"


def detect_injection_patterns(text: str, *, source: str = "mention") -> list[str]:
    """Detect known prompt-injection patterns in untrusted text. Logs warnings only; never blocks."""
    raw = str(text or "")
    matched = [name for name, pat in INJECTION_PATTERNS if pat.search(raw)]
    if matched:
        log.warning("Potential prompt-injection pattern(s) detected in %s: %s", source, ", ".join(matched))
    return matched


def _wrap_value(val: Any, *, kind: str) -> Any:
    if isinstance(val, str):
        detect_injection_patterns(val, source=kind)
        return wrap_untrusted(val, kind=kind)
    if isinstance(val, list):
        return [_wrap_value(item, kind=kind) for item in val]
    if isinstance(val, dict):
        return {k: _wrap_value(v, kind=kind) for k, v in val.items()}
    return val


def wrap_turn_input(input_obj: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of `input_obj` with all channel, alert, and tool-output fields wrapped as untrusted data."""
    wrapped = copy.deepcopy(input_obj)
    for key in list(wrapped.keys()):
        if key in UNTRUSTED_KEYS and wrapped[key] is not None:
            wrapped[key] = _wrap_value(wrapped[key], kind=key)
    return wrapped
