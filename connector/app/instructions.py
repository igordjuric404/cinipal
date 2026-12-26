"""Resolve instruction blocks from lowest to highest precedence."""

from dataclasses import dataclass

from .store import instructions

LABELS = {
    "org_guidance": "CINIPAL.md",
    "worker": "Worker instructions",
    "personal": "Personal instructions",
    "channel": "Slack channel instructions",
}


@dataclass(frozen=True)
class Context:
    surface: str
    owner_id: str | None = None
    channel_id: str | None = None
    worker_id: str | None = None


def resolve(store, org_id: str, context: Context) -> list[dict[str, str]]:
    scopes = [("org_guidance", None), ("worker", context.worker_id), ("personal", context.owner_id)]
    if context.surface == "slack_channel":
        scopes.append(("channel", context.channel_id))
    blocks = []
    for layer, subject in scopes:
        body = instructions.get(store, org_id, layer, subject)
        if not body:
            continue
        try:
            instructions.validate(layer, body)
        except ValueError:
            continue
        blocks.append({"layer": layer, "label": LABELS[layer], "body": body})
    return blocks
