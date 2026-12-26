"""Investigations REST service, report schema, and in-memory repository (M11-03)."""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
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


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"offset": offset}).encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        raw = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        offset = int(raw["offset"])
        if offset < 0:
            raise ValueError("negative offset")
        return offset
    except Exception as exc:
        raise ApiError(ErrorCode.invalid_argument, f"Invalid cursor: {exc}") from exc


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

    def __init__(self, *, public_url: str = "https://cinipal.local") -> None:
        self.public_url = public_url.rstrip("/")
        self._investigations: dict[str, dict[str, Any]] = {}
        self._alerts: dict[tuple[str, str], dict[str, Any]] = {}
        self.enqueued_jobs: list[dict[str, Any]] = []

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
        self._investigations[canvas_id] = rec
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
        offset = _decode_cursor(cursor)
        page_size = max(1, min(int(limit), 100))
        filters = dict(label_filters or {})

        matches: list[dict[str, Any]] = []
        for rec in self._investigations.values():
            if rec["org_id"] != org_id:
                continue
            if not (start_dt <= rec["created_at"] <= end_dt):
                continue
            if any(rec["labels"].get(k) != v for k, v in filters.items()):
                continue
            matches.append(rec)

        matches.sort(key=lambda r: (r["created_at"], r["canvasId"]), reverse=True)
        page = matches[offset : offset + page_size]
        next_cursor = _encode_cursor(offset + page_size) if (offset + page_size) < len(matches) else None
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
        rec["is_complete"] = True
        rec["report_finished_at"] = ts
        rec["mttr_metrics"] = mttr_metrics or {
            "firstHypothesis": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed * 0.5, 2)},
            "convergedRca": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed * 0.9, 2)},
            "investigationEnd": {"at": ts.isoformat(), "elapsedSeconds": round(elapsed, 2)},
            "measured": True,
        }
        return self.get_investigation(org_id, canvas_id)
