"""Unit tests for M11-03 Investigations REST API: start, list, get, paging, and report versions."""

import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
BASE_NOW = datetime(2026, 12, 26, 15, 0, 0, tzinfo=timezone.utc)


def _setup(now_ref: list[datetime] | None = None):
    clock_box = now_ref or [BASE_NOW]
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "oncall@example.com", "pw", role="admin")
    plain = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=ORG_ID,
            kind="personal",
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=clock_box[0],
        )
    )
    repo = InMemoryInvestigationRepository(public_url="https://api.cinipal.test")
    repo.register_alert(ORG_ID, "alert-1", name="StalePrices", labels={"service": "pricing", "env": "prod"})
    app = create_app(auth_store=auth_store, investigation_repo=repo, org_id=ORG_ID, clock=lambda: clock_box[0])
    client = TestClient(app)
    return client, repo, plain, clock_box


def test_post_one_of_two_auth_and_alert_lookup():
    client, repo, key, _clock = _setup()
    hdr = {"Authorization": f"Bearer {key}"}

    # No key -> 401 unauthenticated.
    unauth = client.post("/api/v1/investigations", json={"source": "Checkout 500s"})
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthenticated"

    # Both source and alertId -> 400 invalid_argument.
    both = client.post("/api/v1/investigations", headers=hdr, json={"source": "x", "alertId": "alert-1"})
    assert both.status_code == 400
    assert both.json()["error"]["code"] == "invalid_argument"

    # Neither source nor alertId -> 400 invalid_argument.
    neither = client.post("/api/v1/investigations", headers=hdr, json={})
    assert neither.status_code == 400
    assert neither.json()["error"]["code"] == "invalid_argument"

    # Unknown alertId -> 404 not_found.
    missing_alert = client.post("/api/v1/investigations", headers=hdr, json={"alertId": "does-not-exist"})
    assert missing_alert.status_code == 404
    assert missing_alert.json()["error"]["code"] == "not_found"

    # Valid source -> 202 with canvasId and canvasUrl, enqueued asynchronously.
    ok = client.post("/api/v1/investigations", headers=hdr, json={"source": "High latency on checkout"})
    assert ok.status_code == 202
    body = ok.json()
    assert body["canvasId"]
    assert body["canvasUrl"].endswith(f"/investigations/{body['canvasId']}")
    assert len(repo.enqueued_jobs) == 1


def test_list_default_window_label_and_filters_and_3_page_cursor():
    clock_box = [BASE_NOW]
    client, repo, key, _ = _setup(clock_box)
    hdr = {"Authorization": f"Bearer {key}"}

    # Old investigation 2 hours ago (outside default 1h window).
    repo.start_investigation(
        ORG_ID,
        source="old-inc",
        alert_id=None,
        labels={"service": "pricing", "env": "prod"},
        now=BASE_NOW - timedelta(hours=2),
    )

    # 5 recent investigations within the last hour.
    created_ids: list[str] = []
    for i in range(5):
        lbls = {"service": "pricing", "env": "prod"} if i < 2 else {"service": "orders", "env": "prod"}
        r = repo.start_investigation(
            ORG_ID,
            source=f"recent-{i}",
            alert_id=None,
            labels=lbls,
            now=BASE_NOW - timedelta(minutes=5 * (i + 1)),
        )
        created_ids.append(r["canvasId"])

    # Default list returns only the 5 items from the last hour (excludes 2h-old item).
    default_list = client.get("/api/v1/investigations", headers=hdr)
    assert default_list.status_code == 200
    assert len(default_list.json()["items"]) == 5

    # Two label.* filters are ANDed.
    filtered = client.get(
        "/api/v1/investigations?label.service=pricing&label.env=prod",
        headers=hdr,
    )
    assert filtered.status_code == 200
    assert len(filtered.json()["items"]) == 2

    # 3 pages of size 2 -> 2 + 2 + 1 = 5 unique ids, zero duplicates.
    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        url = "/api/v1/investigations?limit=2" + (f"&cursor={cursor}" if cursor else "")
        resp = client.get(url, headers=hdr)
        assert resp.status_code == 200
        data = resp.json()
        seen.extend(item["canvasId"] for item in data["items"])
        pages += 1
        cursor = data["nextCursor"]
        if cursor is None:
            break
    assert pages == 3
    assert len(seen) == 5
    assert len(set(seen)) == 5


def test_get_running_then_complete_with_mttr_and_report_versions():
    client, repo, key, _clock = _setup()
    hdr = {"Authorization": f"Bearer {key}"}

    # Unknown id -> 404.
    assert client.get("/api/v1/investigations/unknown-id", headers=hdr).status_code == 404

    started = client.post("/api/v1/investigations", headers=hdr, json={"alertId": "alert-1"}).json()
    cid = started["canvasId"]

    # While running: isComplete false, mttrMetrics null.
    running = client.get(f"/api/v1/investigations/{cid}", headers=hdr).json()
    assert running["isComplete"] is False
    assert running["mttrMetrics"] is None

    # After completion: isComplete true, mttrMetrics + reports[].versions[].content present.
    repo.complete_investigation(
        ORG_ID,
        cid,
        report_content={
            "rootCauseSummary": "Price cache expired without refresh",
            "confidence": "High",
            "citations": [{"source": "loki", "query": '{service="orders-sync"}'}],
            "anomalies": ["price_staleness_seconds > 300"],
            "timeline": [{"at": "2026-12-26T14:55:00Z", "event": "Cache TTL expired"}],
            "nextSteps": ["Flush price cache"],
        },
        finished_at=BASE_NOW + timedelta(seconds=42),
    )
    done = client.get(f"/api/v1/investigations/{cid}", headers=hdr).json()
    assert done["isComplete"] is True
    assert done["mttrMetrics"]["measured"] is True
    assert done["reports"][0]["versions"][0]["content"]["confidence"] == "High"
