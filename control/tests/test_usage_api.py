"""Control-plane tests for M12-11 analytics and usage API routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import metering
from app.store import limits as store_limits
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class UsageWorld:
    def __init__(self, tmp_path) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID, clock=self.clock)
        assert check_route_permissions(self.app) == []

        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
        )

    def sign_in_browser(self, email: str, password: str) -> tuple[TestClient, str]:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        assert client.get("/auth/providers").status_code == 200
        csrf = client.cookies.get("cinipal_csrf", "")
        resp = client.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 200
        return client, client.cookies.get("cinipal_csrf", "")


def test_usage_and_analytics_routes_require_admin_role(tmp_path):
    world = UsageWorld(tmp_path)
    anon = TestClient(world.app, base_url=world.settings.public_url)

    assert anon.get("/api/v1/usage").status_code == 401
    assert anon.get("/admin/usage").status_code == 401
    assert anon.get("/api/v1/usage/me").status_code == 401
    assert anon.get("/api/v1/analytics/summary").status_code == 401
    assert anon.get("/api/v1/analytics/sessions?metric=sessions").status_code == 401

    member_client, _ = world.sign_in_browser("member@example.test", "member-pass-1234")
    # Org usage and analytics are Admin-only (REQ-VIS-001).
    assert member_client.get("/api/v1/usage").status_code == 403
    assert member_client.get("/admin/usage").status_code == 403
    assert member_client.get("/api/v1/analytics/summary").status_code == 403
    assert member_client.get("/api/v1/analytics/sessions?metric=sessions").status_code == 403
    # Signed-in member can still read their own usage.
    me_resp = member_client.get("/api/v1/usage/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["source"] == "metered"


def test_usage_totals_match_ledger_sums_per_billable_action(tmp_path):
    world = UsageWorld(tmp_path)
    limit_store = world.app.state.limit_store
    assert limit_store is not None

    # Seed fixture usage_events covering all 5 billable actions.
    fixtures = [
        ("chat", "inv-1", 1000, 200, 300, 50, 2, 0.12),
        ("chat", "inv-2", 500, 100, 100, 20, 1, 0.06),
        ("task", "inv-3", 2000, 400, 500, 80, 3, 0.25),
        ("investigation", "inv-4", 5000, 1200, 2000, 300, 6, 0.85),
        ("incident", "inv-5", 3000, 700, 900, 150, 4, 0.44),
        ("triage", "inv-6", 800, 150, 200, 40, 2, 0.09),
    ]
    for action, inv_id, inp, out, cr, cw, turns, cost in fixtures:
        metering.create_usage_event(
            limit_store,
            DEFAULT_ORG_ID,
            turn=action,
            investigation_id=inv_id,
            status="ok",
            input_tokens=inp,
            output_tokens=out,
            cache_read_tokens=cr,
            cache_write_tokens=cw,
            num_turns=turns,
            cost_usd=cost,
            cost_basis="reported",
        )

    # Configure org monthly limits and counters so allowance and limit states populate.
    store_limits.set_limit(
        limit_store,
        org_id=DEFAULT_ORG_ID,
        scope_type="org",
        scope_id=DEFAULT_ORG_ID,
        trigger_class="human",
        window="month",
        value=100,
    )
    store_limits.set_limit(
        limit_store,
        org_id=DEFAULT_ORG_ID,
        scope_type="org",
        scope_id=DEFAULT_ORG_ID,
        trigger_class="auto",
        window="month",
        value=50,
    )
    store_limits.increment_usage_counters(
        limit_store,
        DEFAULT_ORG_ID,
        [("org", DEFAULT_ORG_ID)],
        "auto",
        at=world.clock.now,
        amount=45,
    )

    admin_client, _ = world.sign_in_browser("admin@example.test", "admin-pass-1234")
    resp = admin_client.get("/api/v1/usage")
    assert resp.status_code == 200
    body = resp.json()

    assert body["source"] == "metered"
    assert body["org_id"] == DEFAULT_ORG_ID
    assert [row["billable_action"] for row in body["by_action"]] == list(metering.BILLABLE_ACTIONS)

    by_action = {row["billable_action"]: row for row in body["by_action"]}
    assert by_action["chat"]["units"] == 2
    assert by_action["chat"]["input_tokens"] == 1500
    assert by_action["chat"]["output_tokens"] == 300
    assert by_action["chat"]["total_tokens"] == 1500 + 300 + 400 + 70
    assert by_action["chat"]["num_turns"] == 3
    assert by_action["chat"]["cost_available"] is True
    assert abs(by_action["chat"]["cost_usd"] - 0.18) < 1e-6

    assert by_action["task"]["units"] == 1
    assert by_action["investigation"]["units"] == 1
    assert by_action["incident"]["units"] == 1
    assert by_action["triage"]["units"] == 1

    # Totals must equal the exact sum across all 5 billable actions.
    totals = body["totals"]
    assert totals["units"] == sum(row["units"] for row in body["by_action"]) == 6
    assert totals["input_tokens"] == sum(row["input_tokens"] for row in body["by_action"])
    assert totals["output_tokens"] == sum(row["output_tokens"] for row in body["by_action"])
    assert totals["total_tokens"] == sum(row["total_tokens"] for row in body["by_action"])
    assert totals["num_turns"] == sum(row["num_turns"] for row in body["by_action"]) == 18
    assert totals["cost_available"] is True
    assert abs(totals["cost_usd"] - sum(f[7] for f in fixtures)) < 1e-6

    # Org monthly allowance sums org/month limits (100 + 50 = 150) and counter usage (45).
    allowance = body["allowance"]
    assert allowance["limit"] == 150
    assert allowance["used"] == 45
    assert allowance["remaining"] == 105
    assert allowance["used_pct"] == 30.0
    assert allowance["window"] == "month"

    # M12-05 limit states surfaced accurately (45/50 is ok; lowering below usage triggers blocked_until_raised_or_reset).
    assert len(body["limits"]) == 2
    auto_lim = next(item for item in body["limits"] if item["trigger_class"] == "auto")
    assert auto_lim["state"] == "ok"
    assert auto_lim["used"] == 45
    assert auto_lim["value"] == 50

    store_limits.set_limit(
        limit_store,
        org_id=DEFAULT_ORG_ID,
        scope_type="org",
        scope_id=DEFAULT_ORG_ID,
        trigger_class="auto",
        window="month",
        value=40,
    )
    warn_body = admin_client.get("/api/v1/usage").json()
    auto_warn = next(item for item in warn_body["limits"] if item["trigger_class"] == "auto")
    assert auto_warn["state"] == "blocked_until_raised_or_reset"
    assert auto_warn["headroom"] is False
    assert len(warn_body["warnings"]) == 1

    # /admin/usage returns the same shape.
    admin_alias = admin_client.get("/admin/usage")
    assert admin_alias.status_code == 200
    assert admin_alias.json()["totals"] == body["totals"]


def test_usage_subscription_cost_basis_omits_fake_dollar_total(tmp_path):
    world = UsageWorld(tmp_path)
    limit_store = world.app.state.limit_store
    assert limit_store is not None

    metering.create_usage_event(
        limit_store,
        DEFAULT_ORG_ID,
        turn="investigation",
        investigation_id="inv-sub",
        status="ok",
        input_tokens=4000,
        output_tokens=900,
        cache_read_tokens=1000,
        cache_write_tokens=100,
        num_turns=5,
        cost_usd=None,
        cost_basis="subscription",
    )

    admin_client, _ = world.sign_in_browser("admin@example.test", "admin-pass-1234")
    body = admin_client.get("/api/v1/usage").json()
    assert body["totals"]["units"] == 1
    assert body["totals"]["total_tokens"] == 6000
    assert body["totals"]["num_turns"] == 5
    assert body["totals"]["cost_available"] is False
    assert body["totals"]["cost_usd"] is None
    assert body["totals"]["cost_basis"] == "subscription"
    assert body["totals"]["cost_display"] == "unavailable"


def test_analytics_summary_and_sessions_shapes_for_7_30_90_days(tmp_path):
    world = UsageWorld(tmp_path)
    admin_client, _ = world.sign_in_browser("admin@example.test", "admin-pass-1234")

    for window in ("7d", "30d", "90d"):
        resp = admin_client.get(f"/api/v1/analytics/summary?window={window}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["org_id"] == DEFAULT_ORG_ID
        assert {"start", "end", "previous_start", "previous_end"} <= set(body["window"].keys())
        metrics = body["metrics"]
        for key in (
            "sessions",
            "active_users",
            "sessions_per_user",
            "new_users",
            "by_origin",
            "top_users",
            "top_channels",
            "top_investigators",
        ):
            assert key in metrics
            assert "current" in metrics[key] and "previous" in metrics[key]

    sessions_resp = admin_client.get("/api/v1/analytics/sessions?metric=sessions&window=7d")
    assert sessions_resp.status_code == 200
    s_body = sessions_resp.json()
    assert s_body["metric"] == "sessions"
    assert s_body["period"] == "current"
    assert isinstance(s_body["items"], list)
