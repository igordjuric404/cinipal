"""M04-04 unit tests: sessions scoping per role/key kind, sliding-window rate limiter, MCP 401 header, OAuth-only admin check."""

from datetime import datetime, timedelta, timezone

import pytest

from api.errors import ApiError, ErrorCode
from control.api.mcp import require_oauth_admin
from control.api.sessions import decode_cursor, encode_cursor, resolve_session_scope
from control.auth import Principal, mcp_oauth_metadata_url, mcp_www_authenticate_header
from control.ratelimit import MemoryRateLimiter
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, ApiSession, InvestigationRecord, MemoryAuthStore, User

ORG_B = "00000000-0000-4000-8000-000000000002"


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 19, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.mark.parametrize("role,key_kind,expected", [
    ("admin", None, "all"),
    ("admin", "personal", "all"),
    ("admin", "admin", "all"),
    ("admin", "service_account", "created_only"),
    ("member", None, "created_or_viewed"),
    ("member", "personal", "created_or_viewed"),
    ("member", "service_account", "created_only"),
])
def test_session_scope_allowed_combinations(role, key_kind, expected):
    assert resolve_session_scope(role, key_kind) == expected


@pytest.mark.parametrize("role,key_kind", [
    ("admin", "mcp"),
    ("member", "mcp"),
    ("member", "admin"),
    ("admin", "unknown"),
    ("member", "unknown"),
    ("admin", ""),
    ("member", "bot"),
    ("guest", "personal"),
    (None, None),
    (None, "personal"),
])
def test_session_scope_rejects_unknown_key_types_and_roles_with_403(role, key_kind):
    with pytest.raises(ApiError) as exc_info:
        resolve_session_scope(role, key_kind)
    assert exc_info.value.status == 403
    assert exc_info.value.code == ErrorCode.permission_denied


def test_store_sessions_filtering_first_view_and_org_isolation():
    store = MemoryAuthStore()
    store.upsert_org(ORG_B, "org-b")
    t0 = datetime(2026, 12, 25, 19, 0, tzinfo=timezone.utc)

    s_member_created = store.add_api_session(ApiSession(
        id="sess-1", org_id=DEFAULT_ORG_ID, investigation_id="inv-1", api_version="v1",
        created_by_user_id="user-m1", created_at=t0 + timedelta(seconds=1),
    ))
    s_other_viewed = store.add_api_session(ApiSession(
        id="sess-2", org_id=DEFAULT_ORG_ID, investigation_id="inv-2", api_version="v1",
        created_by_user_id="user-m2", created_at=t0 + timedelta(seconds=2),
    ))
    s_other_unviewed = store.add_api_session(ApiSession(
        id="sess-3", org_id=DEFAULT_ORG_ID, investigation_id="inv-3", api_version="v1",
        created_by_user_id="user-m2", created_at=t0 + timedelta(seconds=3),
    ))
    # V2 session must never appear in V1 listings.
    store.add_api_session(ApiSession(
        id="sess-v2", org_id=DEFAULT_ORG_ID, investigation_id="inv-4", api_version="v2",
        created_by_user_id="user-m1", created_at=t0 + timedelta(seconds=4),
    ))
    # Another org's V1 session must never leak into DEFAULT_ORG_ID.
    store.add_api_session(ApiSession(
        id="sess-org-b", org_id=ORG_B, investigation_id="inv-b", api_version="v1",
        created_by_user_id="user-m1", created_at=t0 + timedelta(seconds=5),
    ))

    # First view inserts once; second view is a no-op.
    assert store.record_session_view(DEFAULT_ORG_ID, s_other_viewed.id, "user-m1", t0 + timedelta(seconds=10)) is True
    assert store.record_session_view(DEFAULT_ORG_ID, s_other_viewed.id, "user-m1", t0 + timedelta(seconds=20)) is False

    # Admin sees all V1 sessions in DEFAULT_ORG_ID, newest first, and no V2 or ORG_B sessions.
    all_v1, next_cursor = store.list_api_sessions(DEFAULT_ORG_ID, api_version="v1", scope="all")
    assert [s.id for s in all_v1] == [s_other_unviewed.id, s_other_viewed.id, s_member_created.id]
    assert next_cursor is None

    # Member personal key sees created or viewed only.
    m1_rows, _ = store.list_api_sessions(
        DEFAULT_ORG_ID, api_version="v1", scope="created_or_viewed", user_id="user-m1",
    )
    assert [s.id for s in m1_rows] == [s_other_viewed.id, s_member_created.id]

    # Service-account key sees created only (not viewed).
    sa_rows, _ = store.list_api_sessions(
        DEFAULT_ORG_ID, api_version="v1", scope="created_only", user_id="user-m1",
    )
    assert [s.id for s in sa_rows] == [s_member_created.id]

    # Cross-org probe with unknown org returns empty list.
    empty, _ = store.list_api_sessions("00000000-0000-4000-8000-000000000099", api_version="v1", scope="all")
    assert empty == []


def test_cursor_roundtrip_and_invalid_cursor():
    ts = datetime(2026, 12, 25, 19, 30, 15, tzinfo=timezone.utc)
    encoded = encode_cursor(ts, "sess-42")
    assert decode_cursor(encoded) == (ts, "sess-42")

    with pytest.raises(ApiError) as exc_info:
        decode_cursor("not-valid-base64!!!")
    assert exc_info.value.status == 400
    assert exc_info.value.code == ErrorCode.invalid_argument


def test_sliding_window_rate_limiter_boundary_and_retry_after():
    clock = FakeClock()
    limiter = MemoryRateLimiter(limit=120, window_seconds=60)

    # First 120 requests in the window succeed.
    for idx in range(120):
        decision = limiter.check(DEFAULT_ORG_ID, "key:tok-1", clock())
        assert decision.allowed is True
        assert decision.remaining == 119 - idx
        assert decision.retry_after is None

    # 121st request at t=0 is rejected with Retry-After = 60.
    blocked = limiter.check(DEFAULT_ORG_ID, "key:tok-1", clock())
    assert blocked.allowed is False
    assert blocked.remaining == 0
    assert blocked.retry_after == 60

    # At t=25.4s, oldest hit (t=0) leaves in 34.6s -> Retry-After = 35.
    clock.advance(seconds=25, milliseconds=400)
    blocked_mid = limiter.check(DEFAULT_ORG_ID, "key:tok-1", clock())
    assert blocked_mid.allowed is False
    assert blocked_mid.retry_after == 35

    # At t=59.9s, Retry-After = 1.
    clock.advance(seconds=34, milliseconds=500)
    blocked_edge = limiter.check(DEFAULT_ORG_ID, "key:tok-1", clock())
    assert blocked_edge.allowed is False
    assert blocked_edge.retry_after == 1

    # At exact t=60.0s boundary, oldest hits leave the window and the request is allowed.
    clock.advance(milliseconds=100)
    allowed_after = limiter.check(DEFAULT_ORG_ID, "key:tok-1", clock())
    assert allowed_after.allowed is True


def test_sliding_window_rate_limiter_two_tokens_do_not_share_window():
    clock = FakeClock()
    limiter = MemoryRateLimiter(limit=120, window_seconds=60)

    for _ in range(120):
        assert limiter.check(DEFAULT_ORG_ID, "key:tok-a", clock()).allowed is True
    assert limiter.check(DEFAULT_ORG_ID, "key:tok-a", clock()).allowed is False

    # Token B gets its own full 120 requests in the same window.
    for _ in range(120):
        assert limiter.check(DEFAULT_ORG_ID, "key:tok-b", clock()).allowed is True
    assert limiter.check(DEFAULT_ORG_ID, "key:tok-b", clock()).allowed is False

    # Same token id in a different org also has its own window.
    assert limiter.check(ORG_B, "key:tok-a", clock()).allowed is True


def test_mcp_401_www_authenticate_header_format():
    settings = Settings(public_url="https://cinipal.example.test", dev_insecure_cookies=False)
    metadata_url = mcp_oauth_metadata_url(settings)
    assert metadata_url == "https://cinipal.example.test/.well-known/oauth-protected-resource"
    header = mcp_www_authenticate_header(settings)
    assert header == f'Bearer resource_metadata="{metadata_url}"'


def test_oauth_only_admin_check_for_list_investigations():
    admin_user = User(id="u-admin", org_id=DEFAULT_ORG_ID, email="a@example.test",
                      oidc_issuer="https://idp", oidc_subject="sub-a", role="admin")
    member_user = User(id="u-member", org_id=DEFAULT_ORG_ID, email="m@example.test",
                       oidc_issuer="https://idp", oidc_subject="sub-m", role="member")

    # Allowed: Org admin signed in through OAuth (oidc).
    oauth_admin = Principal(user=admin_user, role="admin", key_kind=None, auth_method="oidc", session_id="s-1")
    assert require_oauth_admin(oauth_admin) == oauth_admin

    # Rejected with 403: member OAuth, admin personal key, admin MCP key, admin local password, member key.
    denied_principals = [
        Principal(user=member_user, role="member", key_kind=None, auth_method="oidc", session_id="s-2"),
        Principal(user=admin_user, role="admin", key_kind="personal", key_id="k-1", auth_method="api_key"),
        Principal(user=admin_user, role="admin", key_kind="mcp", key_id="k-2", auth_method="api_key"),
        Principal(user=admin_user, role="admin", key_kind=None, auth_method="local", session_id="s-3"),
        Principal(user=member_user, role="member", key_kind="mcp", key_id="k-3", auth_method="api_key"),
    ]
    for principal in denied_principals:
        with pytest.raises(ApiError) as exc_info:
            require_oauth_admin(principal)
        assert exc_info.value.status == 403
        assert exc_info.value.code == ErrorCode.permission_denied

    # Unauthenticated -> 401.
    with pytest.raises(ApiError) as exc_info:
        require_oauth_admin(None)
    assert exc_info.value.status == 401
    assert exc_info.value.code == ErrorCode.unauthenticated


def test_store_investigations_org_isolation():
    store = MemoryAuthStore()
    store.upsert_org(ORG_B, "org-b")
    t0 = datetime(2026, 12, 25, 19, 0, tzinfo=timezone.utc)
    store.add_investigation(InvestigationRecord(id="inv-a1", org_id=DEFAULT_ORG_ID, created_at=t0))
    store.add_investigation(InvestigationRecord(id="inv-b1", org_id=ORG_B, created_at=t0 + timedelta(seconds=1)))

    a_rows, _ = store.list_investigations(DEFAULT_ORG_ID)
    assert [r.id for r in a_rows] == ["inv-a1"]
    b_rows, _ = store.list_investigations(ORG_B)
    assert [r.id for r in b_rows] == ["inv-b1"]
    none_rows, _ = store.list_investigations("00000000-0000-4000-8000-000000000099")
    assert none_rows == []
