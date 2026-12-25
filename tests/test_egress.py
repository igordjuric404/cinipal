"""gateway/http.py: egress allow-list checks happen before any transport call."""
import pytest

from gateway.http import EgressConfig, EgressDeniedError, EgressHTTPClient


class FakeTransport:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return {"ok": True}


def client(patterns=(), *, allow_all=False, transport=None, events=None):
    return EgressHTTPClient(
        EgressConfig(tuple(patterns), allow_all_domains=allow_all),
        transport=transport or FakeTransport(),
        event_writer=events.append if events is not None else None,
    )


def test_unlisted_domain_is_rejected_before_transport_and_event_has_only_host():
    transport = FakeTransport()
    written = []
    c = client(["api.example.com"], transport=transport, events=written)

    with pytest.raises(EgressDeniedError, match="not matched"):
        c.get("https://evil.example.com/path?token=secret-token")

    assert transport.calls == []
    assert len(written) == 1
    assert written[0]["type"] == "egress_refused"
    assert written[0]["host"] == "evil.example.com"
    assert "secret-token" not in str(written[0])
    assert "token=" not in str(written[0])


def test_empty_or_omitted_list_denies_by_default_without_transport():
    for config in (EgressConfig(), EgressConfig.from_mapping({})):
        transport = FakeTransport()
        c = EgressHTTPClient(config, transport=transport)
        with pytest.raises(EgressDeniedError, match="domainAllowList is empty"):
            c.get("https://api.example.com/")
        assert transport.calls == []
        assert c.events[-1]["host"] == "api.example.com"


def test_explicit_admin_allow_all_flag_opts_in_to_legacy_behavior():
    transport = FakeTransport()
    config = EgressConfig.from_mapping({"domainAllowList": [], "allowAllDomains": True})
    c = EgressHTTPClient(config, transport=transport)

    assert c.get("https://anything.example.com/") == {"ok": True}
    assert transport.calls == [("GET", "https://anything.example.com/", {})]
    assert c.events == ()


@pytest.mark.parametrize(
    ("patterns", "url"),
    [
        (["example.com"], "https://example.com/"),
        (["EXAMPLE.com."], "https://example.com./"),
        (["*.example.com"], "https://api.example.com/"),
        (["*.example.com"], "https://deep.api.example.com/"),
    ],
)
def test_exact_and_suffix_patterns_allow_matching_hosts(patterns, url):
    transport = FakeTransport()
    c = client(patterns, transport=transport)
    assert c.get(url) == {"ok": True}
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    ("patterns", "url"),
    [
        (["example.com"], "https://api.example.com/"),
        (["*.example.com"], "https://example.com/"),
        (["*.example.com"], "https://badexample.com/"),
    ],
)
def test_exact_and_suffix_patterns_do_not_overmatch(patterns, url):
    transport = FakeTransport()
    c = client(patterns, transport=transport)
    with pytest.raises(EgressDeniedError):
        c.get(url)
    assert transport.calls == []


@pytest.mark.parametrize(
    "host",
    ["8.8.8.8", "10.0.0.8", "127.0.0.1", "192.168.1.10", "[::1]"],
)
def test_ip_literals_are_refused_unless_listed(host):
    transport = FakeTransport()
    c = client(["*.example.com"], transport=transport, events=[])
    with pytest.raises(EgressDeniedError, match="IP literal"):
        c.get(f"http://{host}/")
    assert transport.calls == []


@pytest.mark.parametrize(
    ("pattern", "url"),
    [
        ("8.8.8.8", "https://8.8.8.8/"),
        ("10.0.0.8", "https://10.0.0.8/"),
        ("[::1]", "http://[::1]/"),
    ],
)
def test_exactly_listed_ip_literals_are_allowed(pattern, url):
    transport = FakeTransport()
    c = client([pattern], transport=transport)
    assert c.get(url) == {"ok": True}
    assert len(transport.calls) == 1


def test_ip_literals_still_need_an_exact_listing_when_allow_all_is_enabled():
    transport = FakeTransport()
    c = client(allow_all=True, transport=transport)
    with pytest.raises(EgressDeniedError, match="IP literal"):
        c.get("http://10.1.2.3/")
    assert transport.calls == []


def test_config_mapping_uses_domain_allow_list_and_is_immutable():
    config = EgressConfig.from_mapping({"domainAllowList": ["api.example.com"]})
    assert config.domain_allow_list == ("api.example.com",)
    with pytest.raises(AttributeError):
        config.allow_all_domains = True


@pytest.mark.parametrize(
    "patterns",
    [["*"], ["bad host.example.com"], ["https://example.com"], ["example.com:443"]],
)
def test_invalid_host_patterns_fail_config_validation(patterns):
    with pytest.raises(ValueError):
        EgressConfig(tuple(patterns))
