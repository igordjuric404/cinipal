"""Sandbox stop, sub-agent cancellation propagation, and standby/resume (M17-10).

Implements:
- REQ-DEP-206: stop cancels in-flight turn containers, propagates cancellation
  to every sub-agent container (`<container>-sub-<n>`), removes containers and
  per-sandbox networks while preserving the session volume, closes the
  transcript with an explicit end reason, and audits the stop with actor id.
- REQ-DEP-180: per-investigation sandbox volume (`cinipal-agent-state-<id>`)
  persists across connector restarts and detaches/reattaches cleanly across
  standby idle periods with no state loss.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from . import audit
from .store import DEFAULT_ORG_ID
from .store import audit as store_audit

END_REASONS = frozenset({"stopped_by_user", "timeout", "error", "completed"})
DEFAULT_STANDBY_SECONDS = int(os.environ.get("CINIPAL_SANDBOX_STANDBY_SECONDS", "1800"))


def sandbox_volume_name(investigation_id: str) -> str:
    """Persistent Docker volume name for an investigation sandbox (matches agent.py)."""
    return f"cinipal-agent-state-{investigation_id}"


def subagent_container_name(parent_container: str, index: int) -> str:
    """M07 sub-agent container naming scheme: `<container>-sub-<n>`."""
    return f"{parent_container}-sub-{index}"


class DockerClient(Protocol):
    """Minimal Docker interface so unit tests can inject a fake client with no network."""

    def kill(self, container: str) -> None: ...
    def remove_container(self, container: str) -> None: ...
    def list_containers(self, prefix: str) -> list[str]: ...
    def remove_network(self, network: str) -> None: ...


class SubprocessDockerClient:
    """Default Docker CLI wrapper."""

    def kill(self, container: str) -> None:
        subprocess.run(["docker", "kill", container], capture_output=True, timeout=15)

    def remove_container(self, container: str) -> None:
        result = subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=15)
        if result.returncode and container in self.list_containers(container):
            raise RuntimeError("Runner could not remove the managed container")

    def list_containers(self, prefix: str) -> list[str]:
        res = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode != 0:
            raise RuntimeError("Runner could not list managed containers")
        return [line.strip() for line in res.stdout.splitlines() if line.strip().startswith(prefix)]

    def remove_network(self, network: str) -> None:
        subprocess.run(["docker", "network", "rm", network], capture_output=True, check=True, timeout=15)


@dataclass
class SandboxState:
    investigation_id: str
    volume: str
    session_id: str | None = None
    owner_id: str | None = None
    active_container: str | None = None
    subagent_containers: list[str] = field(default_factory=list)
    sandbox_network: str | None = None
    status: str = "active"  # active | standby | ended
    end_reason: str | None = None
    last_active_at: float = 0.0


class SandboxManager:
    """Coordinates in-flight turn cancellation, standby detach, and session resume."""

    def __init__(
        self,
        *,
        docker: DockerClient | None = None,
        events: Any = None,
        store: Any = None,
        org_id: str = DEFAULT_ORG_ID,
        clock: Callable[[], float] | None = None,
        standby_seconds: int = DEFAULT_STANDBY_SECONDS,
        can_follow_up: Callable[[str, str, str | None], bool] | None = None,
    ) -> None:
        self._docker: DockerClient = docker or SubprocessDockerClient()
        self._events = events
        self._store = store
        self._org_id = org_id
        self._clock: Callable[[], float] = clock or time.time
        self._standby_seconds = max(1, int(standby_seconds))
        self._can_follow_up = can_follow_up
        self._lock = threading.Lock()
        self._sandboxes: dict[str, SandboxState] = {}

    def _is_allowed(self, state: SandboxState, actor_id: str, actor_role: str | None) -> bool:
        if self._can_follow_up is not None:
            return bool(self._can_follow_up(actor_id, state.investigation_id, actor_role))
        if actor_role and actor_role.lower() in ("admin", "owner"):
            return True
        if state.owner_id is None:
            return bool(actor_id)
        return actor_id == state.owner_id

    def register_turn(
        self,
        investigation_id: str,
        container: str,
        *,
        session_id: str | None = None,
        owner_id: str | None = None,
        sandbox_network: str | None = None,
        subagents: list[str] | None = None,
    ) -> SandboxState:
        now = self._clock()
        with self._lock:
            st = self._sandboxes.get(investigation_id)
            if st is None:
                st = SandboxState(
                    investigation_id=investigation_id,
                    volume=sandbox_volume_name(investigation_id),
                    session_id=session_id,
                    owner_id=owner_id,
                    last_active_at=now,
                )
                self._sandboxes[investigation_id] = st
            st.active_container = container
            if session_id:
                st.session_id = session_id
            if owner_id:
                st.owner_id = owner_id
            if sandbox_network is not None:
                st.sandbox_network = sandbox_network
            if subagents:
                for sub in subagents:
                    if sub not in st.subagent_containers:
                        st.subagent_containers.append(sub)
            st.status = "active"
            st.end_reason = None
            st.last_active_at = now
            return st

    def register_subagent(self, investigation_id: str, container: str) -> None:
        with self._lock:
            st = self._sandboxes.get(investigation_id)
            if st is not None and container not in st.subagent_containers:
                st.subagent_containers.append(container)

    def get(self, investigation_id: str) -> SandboxState | None:
        with self._lock:
            return self._sandboxes.get(investigation_id)

    def stop_investigation(
        self,
        investigation_id: str,
        *,
        actor_id: str,
        actor_role: str | None = None,
        reason: str = "stopped_by_user",
        known_containers: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        """Cancel in-flight turn + all sub-agents, release container/network, keep volume, close transcript."""
        if reason not in END_REASONS:
            raise ValueError(f"invalid end reason: {reason!r}")
        if not actor_id:
            raise PermissionError("actor_id is required to stop an investigation")

        with self._lock:
            st = self._sandboxes.get(investigation_id)
            if st is None:
                st = SandboxState(
                    investigation_id=investigation_id,
                    volume=sandbox_volume_name(investigation_id),
                    last_active_at=self._clock(),
                )
                self._sandboxes[investigation_id] = st
            if not self._is_allowed(st, actor_id, actor_role):
                raise PermissionError(f"user {actor_id!r} is not permitted to stop investigation {investigation_id!r}")

            parents = tuple(dict.fromkeys(name for name in (st.active_container, *known_containers) if name))
            targets = dict.fromkeys((*parents, *st.subagent_containers))
            network = st.sandbox_network

        for parent in parents:
            targets.update(dict.fromkeys(self._docker.list_containers(f"{parent}-sub-")))

        # 1. Record stop_requested before killing containers.
        self._emit_event(
            investigation_id,
            "stop_requested",
            actor_id=actor_id,
            end_reason=reason,
            session_id=st.session_id,
        )

        # 2. Kill and remove parent + all sub-agent containers.
        killed: list[str] = []
        for cname in targets:
            self._docker.kill(cname)
            self._docker.remove_container(cname)
            killed.append(cname)

        # 3. Release per-sandbox network (never remove the persistent session volume).
        network_removed = False
        if network:
            self._docker.remove_network(network)
            network_removed = True

        # 4. Update state and close transcript with `ended` + end_reason.
        with self._lock:
            if st.active_container and st.active_container not in targets:
                raise RuntimeError("A new container registered during Stop")
            st.active_container = None
            st.subagent_containers.clear()
            st.sandbox_network = None
            st.status = "ended"
            st.end_reason = reason
            st.last_active_at = self._clock()

        self._emit_event(
            investigation_id,
            "ended",
            actor_id=actor_id,
            end_reason=reason,
            session_id=st.session_id,
            killed_containers=len(killed),
        )

        return {
            "ok": True,
            "investigation_id": investigation_id,
            "end_reason": reason,
            "actor_id": actor_id,
            "killed_containers": killed,
            "network_removed": network_removed,
            "volume_preserved": st.volume,
            "session_id": st.session_id,
        }

    def check_standby(self, investigation_id: str) -> bool:
        """Detach an idle sandbox after `standby_seconds` while preserving its volume and session_id."""
        now = self._clock()
        with self._lock:
            st = self._sandboxes.get(investigation_id)
            if st is None or st.status != "active":
                return False
            if (now - st.last_active_at) < self._standby_seconds:
                return False
            container = st.active_container
            st.active_container = None
            st.status = "standby"

        if container:
            self._docker.remove_container(container)
        return True

    def resume(self, investigation_id: str) -> dict[str, Any]:
        """Resume a stopped, standby, or post-restart investigation on its persistent volume."""
        now = self._clock()
        with self._lock:
            st = self._sandboxes.get(investigation_id)
            if st is None:
                st = SandboxState(
                    investigation_id=investigation_id,
                    volume=sandbox_volume_name(investigation_id),
                    last_active_at=now,
                )
                self._sandboxes[investigation_id] = st
            if not st.session_id:
                st.session_id = self._restore_session_id(investigation_id)
            previous_status = st.status
            st.status = "active"
            st.last_active_at = now
            return {
                "investigation_id": investigation_id,
                "volume": st.volume,
                "session_id": st.session_id,
                "resumed_from": previous_status,
            }

    def _restore_session_id(self, investigation_id: str) -> str | None:
        if self._events is None:
            return None
        try:
            rows = self._events.get(investigation_id)
        except Exception:
            return None
        session_id: str | None = None
        for row in rows or ():
            if isinstance(row, dict) and row.get("session_id"):
                session_id = str(row["session_id"])
        return session_id

    def _emit_event(self, investigation_id: str, event_type: str, *, actor_id: str, **fields: Any) -> None:
        payload = {"actor_id": actor_id, **{k: v for k, v in fields.items() if v is not None}}
        if self._events is not None:
            try:
                self._events.add(investigation_id, event_type, **payload)
            except Exception:
                pass
        if self._store is not None:
            ev = audit.AuditEvent(
                org_id=self._org_id,
                category="investigation",
                activity_type=event_type,
                actor_type="user",
                actor_id=actor_id,
                actor_surface="api",
                source_kind="chat",
                incident_id=investigation_id,
                outcome="applied",
                payload={"type": event_type, **payload},
            )
            store_audit.insert_audit_events(self._store, [ev.to_row()])
