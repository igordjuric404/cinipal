"""PagingAdapter interface shared by PagerDuty, Opsgenie and incident.io (M08-08)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

Capability = Literal["read-only", "read-write"]
HUMAN_HANDLED_STATES = frozenset({"acknowledged", "resolved", "reassigned"})


@dataclass(frozen=True)
class ConnectionTestResult:
    ok: bool
    detail: str = ""
    service_id: str | None = None


@dataclass(frozen=True)
class OnCallPerson:
    id: str
    name: str
    email: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PageState:
    page_id: str
    status: str
    assignee_id: str | None = None
    human_handled: bool = False
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WriteResult:
    ok: bool
    changed: bool
    reason: str = ""
    page: PageState | None = None


class PagingAdapter(ABC):
    """Read the paging tool, and write only through the guarded helpers."""

    name: str = ""
    provider: str = ""

    @property
    @abstractmethod
    def capabilities(self) -> Capability:
        """`read-only` refuses every write; `read-write` still needs policy and write access."""

    @abstractmethod
    def test_connection(self) -> ConnectionTestResult:
        """Verify credentials and that pages land on the configured service. Read-only."""

    @abstractmethod
    def on_call(self) -> OnCallPerson | None:
        """Current primary on-call engineer from the paging tool schedule."""

    @abstractmethod
    def page_state(self, page_id: str) -> PageState:
        """Current state of one page. Always read before a write."""

    @abstractmethod
    def escalate(self, page_id: str, reason: str) -> WriteResult:
        """Page the person. Refused when the adapter is read-only or a person already handled the page."""

    @abstractmethod
    def resolve(self, page_id: str, reason: str) -> WriteResult:
        """Close the page. Refused when the adapter is read-only or a person already handled the page."""


def is_human_handled(state: PageState) -> bool:
    return state.human_handled or state.status in HUMAN_HANDLED_STATES
