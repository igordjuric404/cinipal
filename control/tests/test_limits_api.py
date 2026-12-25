"""Control-plane tests for M12-05 Admin-only /admin/limits routes."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.store import events as store_events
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


class LimitsWorld:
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


def test_admin_limits_requires_admin_role(tmp_path):
    world = LimitsWorld(tmp_path)
    anon = TestClient(world.app, base_url=world.settings.public_url)

    assert anon.get("/admin/limits").status_code == 401
    assert anon.put(
        "/admin/limits",
        json={"scope_type": "org", "trigger_class": "human", "window": "day", "value": 10},
    ).status_code == 401

    member_client, member_csrf = world.sign_in_browser("member@example.test", "member-pass-1234")
    assert member_client.get("/admin/limits").status_code == 403
    assert member_client.put(
        "/admin/limits",
        json={"scope_type": "org", "trigger_class": "human", "window": "day", "value": 10},
        headers={"X-CSRF-Token": member_csrf},
    ).status_code == 403


def test_admin_can_set_daily_and_monthly_limits_per_trigger_class(tmp_path):
    world = LimitsWorld(tmp_path)
    admin_client, csrf = world.sign_in_browser("admin@example.test", "admin-pass-1234")

    resp = admin_client.put(
        "/admin/limits",
        json={
            "limits": [
                {"scope_type": "org", "trigger_class": "human", "window": "day", "value": 25},
                {"scope_type": "org", "trigger_class": "human", "window": "month", "value": 500},
                {"scope_type": "org", "trigger_class": "auto", "window": "day", "value": 10},
                {"scope_type": "worker", "scope_id": "worker-1", "trigger_class": "worker", "window": "day", "value": 5},
                {
                    "scope_type": "worker",
                    "scope_id": "worker-1",
                    "trigger_class": "worker",
                    "window": "month",
                    "value": None,
                },
            ]
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["org_id"] == DEFAULT_ORG_ID
    assert body["timezone"] == "UTC"
    assert len(body["items"]) == 5
    assert body["warnings"] == []

    # Verify stored with org_id and Unlimited label for NULL value.
    listed = admin_client.get("/admin/limits").json()
    assert len(listed["items"]) == 5
    assert all(item["org_id"] == DEFAULT_ORG_ID for item in listed["items"])
    unlimited_items = [item for item in listed["items"] if item["value"] is None]
    assert len(unlimited_items) == 1
    assert unlimited_items[0]["label"] == "Unlimited"
    assert unlimited_items[0]["headroom"] is True


def test_limit_below_current_usage_accepted_with_warning_and_blocks_headroom(tmp_path):
    world = LimitsWorld(tmp_path)
    admin_client, csrf = world.sign_in_browser("admin@example.test", "admin-pass-1234")

    # Record 5 units of human usage in the current day window.
    store_limits.increment_usage_counters(
        world.store.db,
        DEFAULT_ORG_ID,
        [("org", DEFAULT_ORG_ID)],
        "human",
        at=world.clock(),
        amount=5,
    )

    resp = admin_client.put(
        "/admin/limits",
        json={"scope_type": "org", "trigger_class": "human", "window": "day", "value": 3},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["limit"]["value"] == 3
    assert body["limit"]["used"] == 5
    assert body["limit"]["headroom"] is False
    assert body["limit"]["state"] == "blocked_until_raised_or_reset"
    assert body["limit"]["warning"] is not None
    assert len(body["warnings"]) == 1

    # Changing limit never alters usage_counters.used.
    used_after, _, _ = store_limits.get_current_usage(
        world.store.db, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", at=world.clock()
    )
    assert used_after == 5

    # has_headroom returns False with blocked_until_raised_or_reset.
    res = store_limits.has_headroom(
        world.store.db, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "human", at=world.clock()
    )
    assert res.headroom is False
    assert res.state == "blocked_until_raised_or_reset"

    # Audit event was written.
    audit = store_events.list_events(world.store.db, DEFAULT_ORG_ID, event_type="limit_updated")
    assert len(audit) == 1
    assert audit[0]["data"]["updated_by"] == world.admin.id
    assert audit[0]["data"]["value"] == 3


def test_admin_limits_timezone_and_validation(tmp_path):
    world = LimitsWorld(tmp_path)
    admin_client, csrf = world.sign_in_browser("admin@example.test", "admin-pass-1234")

    tz_resp = admin_client.put(
        "/admin/limits",
        json={"timezone": "America/New_York"},
        headers={"X-CSRF-Token": csrf},
    )
    assert tz_resp.status_code == 200
    assert tz_resp.json()["timezone"] == "America/New_York"
    assert world.store.get_org(DEFAULT_ORG_ID).timezone == "America/New_York"

    # Invalid timezone rejected with 400.
    bad_tz = admin_client.put(
        "/admin/limits",
        json={"timezone": "Not/A_Timezone"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_tz.status_code == 400

    # Negative limit rejected with 400.
    bad_val = admin_client.put(
        "/admin/limits",
        json={"scope_type": "org", "trigger_class": "human", "window": "day", "value": -1},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_val.status_code == 400

    # Cross-org scope_id rejected with 400.
    cross_org = admin_client.put(
        "/admin/limits",
        json={
            "scope_type": "org",
            "scope_id": "00000000-0000-4000-8000-000000000099",
            "trigger_class": "human",
            "window": "day",
            "value": 5,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert cross_org.status_code == 400


def test_admin_can_set_auto_monthly_cap_and_notification_settings_non_admin_403(tmp_path):
    world = LimitsWorld(tmp_path)

    # Non-admin gets 403 on monthly auto cap and cap notification writes (REQ-VIS-103).
    member_client, member_csrf = world.sign_in_browser("member@example.test", "member-pass-1234")
    forbidden = member_client.put(
        "/admin/limits",
        json={
            "auto_monthly_cap": 50,
            "block_manual_work": True,
            "cap_notify_channel": "C_CAPS",
            "cap_thresholds": [75, 90, 100],
        },
        headers={"X-CSRF-Token": member_csrf},
    )
    assert forbidden.status_code == 403

    # Admin reads defaults: block_manual_work=False, cap_thresholds=[80, 100], auto_monthly_cap=None.
    admin_client, csrf = world.sign_in_browser("admin@example.test", "admin-pass-1234")
    initial = admin_client.get("/admin/limits")
    assert initial.status_code == 200
    init_body = initial.json()
    assert init_body["auto_monthly_cap"] is None
    assert init_body["block_manual_work"] is False
    assert init_body["cap_notify_channel"] is None
    assert init_body["cap_thresholds"] == [80, 100]

    # Admin sets monthly auto cap, block_manual_work, notify channel, and thresholds.
    resp = admin_client.put(
        "/admin/limits",
        json={
            "auto_monthly_cap": 25,
            "block_manual_work": True,
            "cap_notify_channel": "C0123456789",
            "cap_thresholds": [50, 80, 100],
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["auto_monthly_cap"] == 25
    assert body["block_manual_work"] is True
    assert body["cap_notify_channel"] == "C0123456789"
    assert body["cap_thresholds"] == [50, 80, 100]
    assert world.store.get_org(DEFAULT_ORG_ID).block_manual_work is True
    assert world.store.get_org(DEFAULT_ORG_ID).cap_notify_channel == "C0123456789"
    assert world.store.get_org(DEFAULT_ORG_ID).cap_thresholds == (50, 80, 100)

    # Confirm the auto monthly cap is stored as an org auto/month limit row.
    listed = admin_client.get("/admin/limits", params={"trigger_class": "auto", "window": "month"}).json()
    assert len(listed["items"]) == 1
    assert listed["items"][0]["scope_type"] == "org"
    assert listed["items"][0]["value"] == 25

    # Clearing cap_notify_channel with null and setting auto_monthly_cap to null (Unlimited) works.
    cleared = admin_client.put(
        "/admin/limits",
        json={"auto_monthly_cap": None, "cap_notify_channel": None, "block_manual_work": False},
        headers={"X-CSRF-Token": csrf},
    )
    assert cleared.status_code == 200
    cbody = cleared.json()
    assert cbody["auto_monthly_cap"] is None
    assert cbody["cap_notify_channel"] is None
    assert cbody["block_manual_work"] is False

    # Invalid cap thresholds or channel with whitespace return 400.
    bad_thresh = admin_client.put(
        "/admin/limits",
        json={"cap_thresholds": [0, 101]},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_thresh.status_code == 400

    bad_channel = admin_client.put(
        "/admin/limits",
        json={"cap_notify_channel": "C123 bad"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_channel.status_code == 400

