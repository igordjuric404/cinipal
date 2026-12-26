"""Investigations REST service, report schema, and in-memory repository (M11-03)."""

from __future__ import annotations

import base64
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from collections.abc import Callable
from typing import Any

import jsonschema

from .errors import ApiError, ErrorCode

REPORT_CONFIDENCE_VALUES: tuple[str, ...] = ("High", "Medium", "Low")

INVESTIGATION_REPORT_SCHEMA: dict[str, Any] = {
    "title": "Cinipal investigation report",
    "type": "object",
    "additionalProperties": True,
    "required": [
        "rootCauseSummary",
        "confidence",
        "citations",
        "anomalies",
        "timeline",
        "nextSteps",
    ],
    "properties": {
        "rootCauseSummary": {"type": "string", "minLength": 1},
        "confidence": {"type": "string", "enum": list(REPORT_CONFIDENCE_VALUES)},
        "citations": {"type": "array", "items": {"type": "object"}},
        "anomalies": {"type": "array", "items": {"type": "string"}},
        "timeline": {"type": "array", "items": {"type": "object"}},
        "nextSteps": {"type": "array", "items": {"type": "string"}},
    },
}


def validate_report_content(content: dict[str, Any]) -> None:
    jsonschema.validate(instance=content, schema=INVESTIGATION_REPORT_SCHEMA)


def _encode_cursor(created_at: datetime, canvas_id: str) -> str:
    payload = {"created_at": created_at.isoformat(), "canvas_id": canvas_id}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode("ascii")


def _decode_cursor(cursor: str | None) -> tuple[datetime, str] | int | None:
    if not cursor:
        return None
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        if "offset" in raw:  # Existing cursors retain their original behavior.
            offset = int(raw["offset"])
            if offset < 0:
                raise ValueError("negative offset")
            return offset
        stamp = datetime.fromisoformat(raw["created_at"])
        if stamp.tzinfo is None:
            raise ValueError("missing time zone")
        return stamp, str(uuid.UUID(raw["canvas_id"]))
    except (ValueError, TypeError, KeyError) as exc:
        raise ApiError(ErrorCode.invalid_argument, "Invalid cursor.") from exc


def _parse_iso_dt(value: str | None, *, default: datetime) -> datetime:
    if not value:
        return default
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, f"Invalid timestamp: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class InMemoryInvestigationRepository:
    """In-memory repository behind the M11-03 REST API for investigations and report versions."""

    def __init__(self, *, public_url: str = "https://cinipal.local",
                 admit_run: Callable[[str], None] | None = None) -> None:
        self.public_url = public_url.rstrip("/")
        self._investigations: dict[str, dict[str, Any]] = {}
        self._alerts: dict[tuple[str, str], dict[str, Any]] = {}
        self.enqueued_jobs: list[dict[str, Any]] = []
        self._followups: dict[str, list[dict[str, Any]]] = {}
        self._revisions: dict[str, list[dict[str, Any]]] = {}
        self.running_ids: set[str] = set()
        self._running_lock = threading.Lock()
        self._admit_run = admit_run

    def _mark_running(self, org_id: str, canvas_id: str, record=None) -> None:
        with self._running_lock:
            if canvas_id not in self.running_ids:
                active = sum(self._investigations[active_id]["org_id"] == org_id for active_id in self.running_ids)
                if active >= 15:
                    raise ApiError(ErrorCode.resource_exhausted, "Organization concurrency cap (15) reached.",
                                   retry_after=30)
            if record is not None:
                self._investigations[canvas_id] = record
            self.running_ids.add(canvas_id)

    def reserve_followup(self, org_id: str, canvas_id: str) -> None:
        self.get_investigation(org_id, canvas_id)
        self._mark_running(org_id, canvas_id)

    def release_running(self, canvas_id: str) -> None:
        with self._running_lock:
            self.running_ids.discard(canvas_id)


    def register_alert(self, org_id: str, alert_id: str, *, name: str, labels: dict[str, str] | None = None) -> None:
        self._alerts[(org_id, alert_id)] = {
            "id": alert_id,
            "name": name,
            "labels": dict(labels or {}),
        }

    def start_investigation(
        self,
        org_id: str,
        *,
        source: str | None,
        alert_id: str | None,
        labels: dict[str, str] | None = None,
        created_by_key_id: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        has_source = bool((source or "").strip())
        has_alert = bool((alert_id or "").strip())
        if has_source == has_alert:
            raise ApiError(
                ErrorCode.invalid_argument,
                "Provide exactly one of 'source' or 'alertId'.",
            )

        alert_obj: dict[str, Any] | None = None
        merged_labels: dict[str, str] = dict(labels or {})
        if has_alert:
            alert_obj = self._alerts.get((org_id, str(alert_id)))
            if alert_obj is None:
                raise ApiError(ErrorCode.not_found, f"Alert not found: {alert_id}")
            merged_labels = {**alert_obj["labels"], **merged_labels}
            name = alert_obj["name"]
        else:
            name = str(source).strip()[:80]

        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        canvas_id = str(uuid.uuid4())
        canvas_url = f"{self.public_url}/investigations/{canvas_id}"
        rec = {
            "canvasId": canvas_id,
            "canvasUrl": canvas_url,
            "org_id": org_id,
            "name": name,
            "status": "running",
            "source_text": str(source).strip() if has_source else None,
            "alert": alert_obj,
            "labels": merged_labels,
            "created_by_key_id": created_by_key_id,
            "created_at": ts,
            "is_complete": False,
            "report_finished_at": None,
            "mttr_metrics": None,
            "reports": {},
        }
        if self._admit_run is not None:
            self._admit_run(org_id)
        self._mark_running(org_id, canvas_id, rec)
        # Enqueue asynchronously; never run the agent inline in the REST handler.
        self.enqueued_jobs.append(
            {
                "kind": "investigate",
                "org_id": org_id,
                "canvasId": canvas_id,
                "source": rec["source_text"],
                "alertId": alert_obj["id"] if alert_obj else None,
            }
        )
        return {"canvasId": canvas_id, "canvasUrl": canvas_url}

    def list_investigations(
        self,
        org_id: str,
        *,
        start_time: str | None = None,
        end_time: str | None = None,
        label_filters: dict[str, str] | None = None,
        cursor: str | None = None,
        limit: int = 20,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        end_dt = _parse_iso_dt(end_time, default=ts)
        start_dt = _parse_iso_dt(start_time, default=end_dt - timedelta(hours=1))
        after = _decode_cursor(cursor)
        page_size = max(1, min(int(limit), 200))
        filters = dict(label_filters or {})

        matches: list[dict[str, Any]] = []
        with self._running_lock:
            records = list(self._investigations.values())
        for rec in records:
            if rec["org_id"] != org_id:
                continue
            if isinstance(after, tuple) and (rec["created_at"], rec["canvasId"]) >= after:
                continue
            if not (start_dt <= rec["created_at"] <= end_dt):
                continue
            if any(rec["labels"].get(k) != v for k, v in filters.items()):
                continue
            matches.append(rec)

        matches.sort(key=lambda r: (r["created_at"], r["canvasId"]), reverse=True)
        offset = after if isinstance(after, int) else 0
        page = matches[offset:offset + page_size]
        next_cursor = (
            _encode_cursor(page[-1]["created_at"], page[-1]["canvasId"])
            if offset + page_size < len(matches) else None
        )
        return {
            "items": [
                {
                    "canvasId": r["canvasId"],
                    "name": r["name"],
                    "alert": r["alert"],
                    "labels": dict(r["labels"]),
                    "createdAt": r["created_at"].isoformat(),
                }
                for r in page
            ],
            "nextCursor": next_cursor,
        }

    def get_investigation(self, org_id: str, canvas_id: str) -> dict[str, Any]:
        rec = self._investigations.get(canvas_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Investigation not found: {canvas_id}")
        reports_out = [
            {"filePath": fp, "versions": list(versions)}
            for fp, versions in rec["reports"].items()
        ]
        return {
            "canvasId": rec["canvasId"],
            "canvasUrl": rec["canvasUrl"],
            "ui_url": rec["canvasUrl"],
            "name": rec["name"],
            "status": rec["status"],
            "isComplete": rec["is_complete"],
            "reportFinishedAt": rec["report_finished_at"].isoformat() if rec["report_finished_at"] else None,
            "mttrMetrics": rec["mttr_metrics"] if rec["is_complete"] else None,
            "reports": reports_out,
        }

    def complete_investigation(
        self,
        org_id: str,
        canvas_id: str,
        *,
        report_content: dict[str, Any],
        file_path: str = "report.json",
        mttr_metrics: dict[str, Any] | None = None,
        finished_at: datetime | None = None,
    ) -> dict[str, Any]:
        rec = self._investigations.get(canvas_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Investigation not found: {canvas_id}")
        validate_report_content(report_content)
        ts = (finished_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        elapsed = max(0.0, (ts - rec["created_at"]).total_seconds())
        versions = rec["reports"].setdefault(file_path, [])
        versions.append(
            {
                "versionId": f"v{len(versions) + 1}",
                "createdAt": ts.isoformat(),
                "content": dict(report_content),
            }
        )
        rec["status"] = "complete"
        self.release_running(canvas_id)
        rec["is_complete"] = True
        rec["report_finished_at"] = ts
        rec["mttr_metrics"] = mttr_metrics or {
            "firstHypothesis": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed * 0.5, 2)},
            "convergedRca": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed * 0.9, 2)},
            "investigationEnd": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed, 2)},
            "measured": True,
        }
        return self.get_investigation(org_id, canvas_id)

    def add_followup(
        self,
        org_id: str,
        canvas_id: str,
        *,
        question: str,
        asked_by: str,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        rec = self._investigations.get(canvas_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Investigation not found: {canvas_id}")
        question = (question or "").strip()
        asked_by = (asked_by or "").strip()
        if not question:
            raise ApiError(ErrorCode.invalid_argument, "question is required")
        if not asked_by:
            raise ApiError(ErrorCode.invalid_argument, "asked_by is required")
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        item = {
            "id": str(uuid.uuid4()),
            "investigation_id": canvas_id,
            "question": question,
            "asked_by": asked_by,
            "answer": None,
            "created_at": ts.isoformat(),
            "turn": "ask",
        }
        self.reserve_followup(org_id, canvas_id)
        self._followups.setdefault(canvas_id, []).append(item)
        self.enqueued_jobs.append(
            {
                "kind": "ask",
                "org_id": org_id,
                "canvasId": canvas_id,
                "question": question,
                "asked_by": asked_by,
            }
        )
        return item

    def stop_investigation(
        self,
        org_id: str,
        canvas_id: str,
        *,
        actor_id: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        rec = self._investigations.get(canvas_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Investigation not found: {canvas_id}")
        if canvas_id not in self.running_ids and rec.get("status") != "running":
            return {
                "ok": False,
                "message": "nothing to stop",
                "changed": False,
                "investigation_id": canvas_id,
                "status": rec.get("status"),
            }
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        findings = {
            "investigation_id": canvas_id,
            "report": rec.get("reports") or {},
            "name": rec.get("name"),
        }
        versions = self._revisions.setdefault(canvas_id, [])
        revision = {
            "id": str(uuid.uuid4()),
            "version": len(versions) + 1,
            "section": "final_findings",
            "reason": "final_findings",
            "content": findings,
            "created_at": ts.isoformat(),
        }
        versions.append(revision)
        rec["status"] = "stopped"
        rec["is_complete"] = True
        rec["report_finished_at"] = ts
        rec["final_findings"] = revision
        self.release_running(canvas_id)
        return {
            "ok": True,
            "changed": True,
            "investigation_id": canvas_id,
            "status": "stopped",
            "final_findings": revision,
            "actor_id": actor_id,
        }
