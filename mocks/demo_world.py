"""Demo-world seed data shared across all vendor API mocks (M09-15).

Services, alert names, timestamps, and IDs align with Cinipal's demo stack
(`orders-sync` and `payment-webhook`, Grafana alert rules `StalePrices`,
`OrdersSyncErrors`, `OrderQueueBacklog`, `PaymentWebhookFailures`).
"""

from __future__ import annotations

import base64
import copy
from typing import Any

DEMO_TS = "2026-12-25T18:00:00Z"
DEMO_TS_EPOCH = 1798221600


def seed_github() -> dict[str, Any]:
    runbook_md = (
        "---\nrunbook: db-pool\n---\n"
        "# orders-sync DB Pool Exhaustion\n\n"
        "Check `orders_sync_db_pool_in_use` and restart the pool or raise max_conns.\n"
    )
    encoded_runbook = base64.b64encode(runbook_md.encode("utf-8")).decode("ascii")
    return {
        "repos": {
            "cinipal/orders-sync": {
                "id": 1001,
                "name": "orders-sync",
                "full_name": "cinipal/orders-sync",
                "default_branch": "main",
                "private": True,
                "html_url": "https://github.com/cinipal/orders-sync",
            },
            "cinipal/payment-webhook": {
                "id": 1002,
                "name": "payment-webhook",
                "full_name": "cinipal/payment-webhook",
                "default_branch": "main",
                "private": True,
                "html_url": "https://github.com/cinipal/payment-webhook",
            },
        },
        "commits": {
            "cinipal/orders-sync": [
                {
                    "sha": "a1b2c3d4e5f60001",
                    "html_url": "https://github.com/cinipal/orders-sync/commit/a1b2c3d4e5f60001",
                    "commit": {
                        "message": "orders-sync: tune price cache TTL and DB pool timeout",
                        "author": {"name": "demo-bot", "email": "demo@cinipal.test", "date": DEMO_TS},
                    },
                },
                {
                    "sha": "a1b2c3d4e5f60002",
                    "html_url": "https://github.com/cinipal/orders-sync/commit/a1b2c3d4e5f60002",
                    "commit": {
                        "message": "orders-sync: add queue depth metric export",
                        "author": {"name": "demo-bot", "email": "demo@cinipal.test", "date": "2026-12-25T17:30:00Z"},
                    },
                },
                {
                    "sha": "a1b2c3d4e5f60003",
                    "html_url": "https://github.com/cinipal/orders-sync/commit/a1b2c3d4e5f60003",
                    "commit": {
                        "message": "payment-webhook: enforce HMAC signature verification",
                        "author": {"name": "demo-bot", "email": "demo@cinipal.test", "date": "2026-12-25T17:00:00Z"},
                    },
                },
            ],
        },
        "contents": {
            ("cinipal/orders-sync", "runbooks/db-pool.md"): {
                "name": "db-pool.md",
                "path": "runbooks/db-pool.md",
                "sha": "deadbeef0001",
                "type": "file",
                "encoding": "base64",
                "content": encoded_runbook,
            },
        },
        "pulls": {
            "cinipal/orders-sync": [
                {
                    "id": 5001,
                    "number": 1,
                    "state": "open",
                    "title": "Fix orders-sync stale price cache invalidation",
                    "body": "Addresses StalePrices alert.",
                    "html_url": "https://github.com/cinipal/orders-sync/pull/1",
                    "head": {"ref": "fix/stale-prices"},
                    "base": {"ref": "main"},
                },
                {
                    "id": 5002,
                    "number": 2,
                    "state": "open",
                    "title": "Increase DB pool size for orders-sync",
                    "body": "Mitigates OrdersSyncErrors under burst traffic.",
                    "html_url": "https://github.com/cinipal/orders-sync/pull/2",
                    "head": {"ref": "fix/db-pool"},
                    "base": {"ref": "main"},
                },
            ],
        },
        "comments": {
            ("cinipal/orders-sync", 1): [
                {
                    "id": 9001,
                    "body": "Verified against StalePrices demo scenario.",
                    "created_at": DEMO_TS,
                    "html_url": "https://github.com/cinipal/orders-sync/issues/1#issuecomment-9001",
                },
            ],
        },
        "next_id": 10000,
    }


def seed_pagerduty() -> dict[str, Any]:
    return {
        "incidents": [
            {
                "id": "PDINC001",
                "incident_number": 101,
                "title": "StalePrices: orders-sync price cache age > 120s",
                "status": "triggered",
                "urgency": "high",
                "created_at": DEMO_TS,
                "service": {"id": "PDSVC01", "summary": "orders-sync"},
            },
            {
                "id": "PDINC002",
                "incident_number": 102,
                "title": "OrdersSyncErrors: DB connection pool exhausted",
                "status": "triggered",
                "urgency": "high",
                "created_at": "2026-12-25T17:45:00Z",
                "service": {"id": "PDSVC01", "summary": "orders-sync"},
            },
            {
                "id": "PDINC003",
                "incident_number": 103,
                "title": "PaymentWebhookFailures: signature mismatch spike",
                "status": "acknowledged",
                "urgency": "high",
                "created_at": "2026-12-25T17:30:00Z",
                "service": {"id": "PDSVC02", "summary": "payment-webhook"},
                "acknowledgements": [
                    {"at": "2026-12-25T17:31:00Z", "acknowledger": {"id": "PDUSER1", "type": "user_reference"}},
                ],
                "assignments": [
                    {"assignee": {"id": "PDUSER1", "summary": "Alex Chen", "type": "user_reference"}},
                ],
            },
        ],
        "services": [
            {"id": "PDSVC01", "name": "orders-sync", "status": "critical"},
            {"id": "PDSVC02", "name": "payment-webhook", "status": "warning"},
        ],
        "oncalls": [
            {
                "escalation_level": 1,
                "user": {
                    "id": "PDUSER1",
                    "summary": "Alex Chen",
                    "email": "alex.chen@example.test",
                    "type": "user",
                },
                "schedule": {"id": "PDSCHED1", "summary": "Primary on-call"},
                "escalation_policy": {"id": "PDEP1", "summary": "orders-sync"},
            },
        ],
    }


def seed_datadog() -> dict[str, Any]:
    return {
        "monitors": [
            {
                "id": 7001,
                "name": "StalePrices on orders-sync",
                "type": "metric alert",
                "query": "avg(last_5m):avg:orders_sync.price_age_seconds{service:orders-sync} > 120",
                "overall_state": "Alert",
                "muted": False,
                "tags": ["service:orders-sync", "env:demo"],
            },
            {
                "id": 7002,
                "name": "OrderQueueBacklog on orders-sync",
                "type": "metric alert",
                "query": "avg(last_5m):avg:orders_sync.queue_depth{service:orders-sync} > 500",
                "overall_state": "Warn",
                "muted": False,
                "tags": ["service:orders-sync", "env:demo"],
            },
            {
                "id": 7003,
                "name": "PaymentWebhookFailures on payment-webhook",
                "type": "metric alert",
                "query": "sum(last_5m):sum:payment_webhook.failures{service:payment-webhook}.as_count() > 10",
                "overall_state": "Alert",
                "muted": False,
                "tags": ["service:payment-webhook", "env:demo"],
            },
        ],
        "events": [
            {
                "id": 8001,
                "title": "Fault injected: orders-sync StalePrices",
                "text": "Price refresh worker paused in demo environment.",
                "date_happened": DEMO_TS_EPOCH,
                "tags": ["service:orders-sync", "env:demo"],
            },
        ],
        "logs": [
            {
                "id": "ddlog-001",
                "type": "log",
                "attributes": {
                    "service": "orders-sync",
                    "message": "price_cache stale age_s=185 threshold_s=120",
                    "status": "error",
                    "timestamp": DEMO_TS,
                },
            },
            {
                "id": "ddlog-002",
                "type": "log",
                "attributes": {
                    "service": "orders-sync",
                    "message": "db_pool exhausted active=20 max=20 waiting=14",
                    "status": "error",
                    "timestamp": "2026-12-25T17:58:00Z",
                },
            },
            {
                "id": "ddlog-003",
                "type": "log",
                "attributes": {
                    "service": "payment-webhook",
                    "message": "webhook_signature_invalid provider=stripe status=401",
                    "status": "error",
                    "timestamp": "2026-12-25T17:55:00Z",
                },
            },
        ],
        "next_event_id": 8002,
    }


def seed_sentry() -> dict[str, Any]:
    return {
        "issues": [
            {
                "id": "4001",
                "shortId": "ORDERS-1",
                "title": "PoolTimeoutError: orders-sync DB pool exhausted",
                "culprit": "orders_sync.db.acquire",
                "level": "error",
                "status": "unresolved",
                "count": "42",
                "firstSeen": "2026-12-25T17:40:00Z",
                "lastSeen": DEMO_TS,
            },
            {
                "id": "4002",
                "shortId": "ORDERS-2",
                "title": "StalePriceError: cache age 185s exceeds 120s",
                "culprit": "orders_sync.pricing.fetch",
                "level": "error",
                "status": "unresolved",
                "count": "19",
                "firstSeen": "2026-12-25T17:50:00Z",
                "lastSeen": DEMO_TS,
            },
            {
                "id": "4003",
                "shortId": "PAY-1",
                "title": "WebhookSignatureError: invalid HMAC digest",
                "culprit": "payment_webhook.verify",
                "level": "error",
                "status": "unresolved",
                "count": "27",
                "firstSeen": "2026-12-25T17:35:00Z",
                "lastSeen": DEMO_TS,
            },
        ],
        "events": {
            "4001": [
                {
                    "eventID": "evt-4001-a",
                    "title": "PoolTimeoutError: orders-sync DB pool exhausted",
                    "dateCreated": DEMO_TS,
                    "tags": [{"key": "service", "value": "orders-sync"}],
                },
            ],
            "4002": [
                {
                    "eventID": "evt-4002-a",
                    "title": "StalePriceError: cache age 185s exceeds 120s",
                    "dateCreated": DEMO_TS,
                    "tags": [{"key": "service", "value": "orders-sync"}],
                },
            ],
            "4003": [
                {
                    "eventID": "evt-4003-a",
                    "title": "WebhookSignatureError: invalid HMAC digest",
                    "dateCreated": DEMO_TS,
                    "tags": [{"key": "service", "value": "payment-webhook"}],
                },
            ],
        },
    }


def seed_opsgenie() -> dict[str, Any]:
    return {
        "alerts": [
            {
                "id": "og-alert-001",
                "alias": "orders-sync-stale-prices",
                "message": "StalePrices: orders-sync price age > 120s",
                "status": "open",
                "acknowledged": False,
                "priority": "P1",
                "createdAt": DEMO_TS,
                "tags": ["service:orders-sync", "alert:StalePrices"],
            },
            {
                "id": "og-alert-002",
                "alias": "orders-sync-queue-backlog",
                "message": "OrderQueueBacklog: orders-sync queue depth > 500",
                "status": "open",
                "acknowledged": False,
                "priority": "P2",
                "createdAt": "2026-12-25T17:50:00Z",
                "tags": ["service:orders-sync", "alert:OrderQueueBacklog"],
            },
            {
                "id": "og-alert-003",
                "alias": "payment-webhook-failures",
                "message": "PaymentWebhookFailures: payment-webhook 401 spike",
                "status": "open",
                "acknowledged": True,
                "priority": "P1",
                "createdAt": "2026-12-25T17:40:00Z",
                "tags": ["service:payment-webhook", "alert:PaymentWebhookFailures"],
            },
        ],
    }


def seed_incidentio() -> dict[str, Any]:
    return {
        "incidents": [
            {
                "id": "01JINC0001",
                "reference": "INC-1",
                "name": "orders-sync StalePrices degradation",
                "summary": "Price cache age exceeded 120s on orders-sync.",
                "status": "investigating",
                "severity": "major",
                "created_at": DEMO_TS,
            },
            {
                "id": "01JINC0002",
                "reference": "INC-2",
                "name": "payment-webhook signature failures",
                "summary": "Stripe webhook verification failing with 401.",
                "status": "triage",
                "severity": "critical",
                "created_at": "2026-12-25T17:45:00Z",
            },
        ],
        "idempotency": {},
        "next_num": 3,
    }


def seed_linear() -> dict[str, Any]:
    return {
        "teams": [
            {"id": "team-sre", "key": "SRE", "name": "Site Reliability"},
        ],
        "issues": [
            {
                "id": "lin-iss-1",
                "identifier": "SRE-101",
                "title": "Investigate orders-sync StalePrices cache refresh stall",
                "description": "Linked to demo alert StalePrices.",
                "priority": 1,
                "state": "In Progress",
                "teamId": "team-sre",
                "createdAt": DEMO_TS,
                "comments": [],
            },
            {
                "id": "lin-iss-2",
                "identifier": "SRE-102",
                "title": "Harden payment-webhook secret rotation",
                "description": "Linked to demo alert PaymentWebhookFailures.",
                "priority": 2,
                "state": "Todo",
                "teamId": "team-sre",
                "createdAt": "2026-12-25T17:50:00Z",
                "comments": [],
            },
        ],
        "next_num": 103,
        "next_comment": 1,
    }


def seed_all() -> dict[str, Any]:
    return copy.deepcopy(
        {
            "github": seed_github(),
            "pagerduty": seed_pagerduty(),
            "datadog": seed_datadog(),
            "sentry": seed_sentry(),
            "opsgenie": seed_opsgenie(),
            "incidentio": seed_incidentio(),
            "linear": seed_linear(),
        }
    )
