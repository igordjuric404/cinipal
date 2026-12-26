"""Detect skill activation commands in the agent's stream-json lines."""

import shlex

from .skills import SkillInvalid, validate_name


def _command_name(command: str) -> str | None:
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if len(words) != 3 or words[:2] != ["cinipal-knowledge", "skill"]:
        return None
    try:
        return validate_name(words[2])
    except SkillInvalid:
        return None


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    return []


def _shell_command(text: str) -> str:
    """Cursor reports shell calls as Shell(<command>); Claude reports the command itself."""
    value = text.strip()
    if value.startswith("Shell(") and value.endswith(")"):
        return value[len("Shell("):-1].strip()
    return value


def skill_names_in_stream_line(obj: dict) -> list[str]:
    """The valid skill names of `cinipal-knowledge skill <name>` shell calls in one stream line.

    Claude emits assistant/tool_use lines. Cursor emits tool_call lines whose exact command may be
    in `tool`, `input`, `args` or `command`, depending on version. Both shapes are read-only metadata.
    """
    commands: list[str] = []
    if obj.get("type") == "assistant":
        content = ((obj.get("message") or {}).get("content"))
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict) or part.get("type") != "tool_use" or part.get("name") != "Bash":
                    continue
                commands.append(str(((part.get("input") or {}).get("command") or "")))
    elif obj.get("type") == "tool_call":
        commands.extend(_shell_command(text) for text in _strings(obj))

    names: list[str] = []
    for command in commands:
        name = _command_name(command)
        if name is not None and name not in names:
            names.append(name)
    return names
