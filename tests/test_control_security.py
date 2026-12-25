"""M04-01: the pure parts of the web app's sign-in. No network, no app."""
import base64
from datetime import timedelta

import pytest

from control import security
from control.settings import Settings


def test_pkce_challenge_matches_rfc_7636():
    assert security.pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == \
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


@pytest.mark.parametrize("method,cookie,header,ok", [
    ("GET", None, None, True), ("POST", "a", "a", True), ("post", None, None, False),
    ("PUT", "a", None, False), ("PATCH", None, "a", False), ("DELETE", "a", "b", False),
    ("POST", "", "", False), ("POST", "a", "é", False),
])
def test_csrf_double_submit(method, cookie, header, ok):
    assert security.csrf_ok(method, cookie, header) is ok


@pytest.mark.parametrize("value", [
    None, "", "https://evil.test", "//evil.test", "/\\evil.test", "/a\\b", "/a\nb", "/\t/evil.test", "javascript:x"])
def test_return_to_never_leaves_the_site(value):
    assert security.safe_return_to(value) == "/"


def test_return_to_keeps_a_local_path():
    assert security.safe_return_to("/investigations?tab=alerts#x") == "/investigations?tab=alerts#x"


def test_seal_is_bound_to_its_session():
    key = b"k" * 32
    sealed = security.seal(key, "refresh", "session-1")
    assert security.unseal(key, sealed, "session-1") == "refresh"
    with pytest.raises(Exception):
        security.unseal(key, sealed, "session-2")


def test_settings_from_env(tmp_path):
    key = tmp_path / "kek"
    key.write_text(base64.b64encode(b"k" * 32).decode())
    settings = Settings.from_env({"CINIPAL_PUBLIC_URL": "https://c.test/", "CINIPAL_SESSION_TTL_MIN": "5",
                                  "CINIPAL_KEK_PATH": str(key), "CINIPAL_OIDC_EXTRA_HOSTS": "a.test, b.test"})
    assert settings.redirect_uri == "https://c.test/auth/oidc/callback"
    assert settings.session_ttl == timedelta(minutes=5) and settings.kek == b"k" * 32
    assert settings.oidc_extra_hosts == ("a.test", "b.test")
    assert Settings.from_env({"CINIPAL_KEK_PATH": "/dev/null"}).kek is None


def test_plain_http_needs_the_dev_switch_and_localhost():
    provider = {"oidc_issuer": "https://idp.test", "oidc_client_id": "c"}
    assert "HTTPS" in Settings(public_url="http://localhost:3100", **provider).sign_in_problem
    assert Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, **provider).sign_in_problem is None
    with pytest.raises(ValueError):
        Settings(public_url="http://cinipal.example.test", dev_insecure_cookies=True)
    with pytest.raises(ValueError):
        Settings(public_url="https://c.test", oidc_issuer="http://idp.test")
