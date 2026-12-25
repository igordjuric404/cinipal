"""Investigation budget checks and turn-to-class assignment."""

from dataclasses import dataclass
from datetime import datetime

from .store import usage as store_usage

TURN_CLASSES = {
    "investigate": "deep",
    "verify": "deep",
    "ask": "deep",
    "runbook": "deep",
    "triage": "triage",
}


@dataclass(frozen=True)
class BudgetDecision:
    allowed: bool
    usage_class: str
    window: str | None = None
    limit: int | None = None
    count: int = 0
    window_start: datetime | None = None

    @property
    def refused(self) -> bool:
        return not self.allowed

    def event_data(self, turn: str) -> dict:
        data = {
            "turn": turn,
            "class": self.usage_class,
            "window": self.window,
            "limit": self.limit,
            "count": self.count,
        }
        if self.window_start is not None:
            data["window_start"] = self.window_start.isoformat(timespec="seconds")
        return data


def class_for_turn(turn: str) -> str:
    """Budget class of one agent turn. Unknown model turns fail closed as deep work."""
    return TURN_CLASSES.get(str(turn), "deep")


def _decision(row: dict) -> BudgetDecision:
    return BudgetDecision(
        allowed=bool(row["allowed"]),
        usage_class=row["class"],
        window=row.get("window"),
        limit=row.get("limit"),
        count=int(row.get("count") or 0),
        window_start=row.get("window_start"),
    )


def check_and_take(store, org_id: str, usage_class: str, now=None) -> BudgetDecision:
    return _decision(store_usage.check_and_take(store, org_id, usage_class, now=now))


def check_turn(store, org_id: str, turn: str, now=None) -> BudgetDecision:
    return check_and_take(store, org_id, class_for_turn(turn), now=now)


class Budget:
    """Small store-bound facade for callers that prefer the ticket's check_and_take shape."""

    def __init__(self, store):
        self.store = store

    def check_and_take(self, org_id: str, usage_class: str, now=None) -> BudgetDecision:
        return check_and_take(self.store, org_id, usage_class, now=now)

    def check_turn(self, org_id: str, turn: str, now=None) -> BudgetDecision:
        return check_turn(self.store, org_id, turn, now=now)
