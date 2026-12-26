import pytest

from tools.guards import GuardRefusal, configured_indices, configured_range, redact_for_forwarding
from tools.guards import require_query, require_read_endpoint


@pytest.mark.parametrize("verb", ["HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", "CONNECT", "TRACE"])
def test_reject_non_get_verbs(verb):
    with pytest.raises(GuardRefusal, match="read_only"):
        require_read_endpoint("loki", verb, "http://loki/loki/api/v1/query_range")


@pytest.mark.parametrize(("kind", "prefix", "paths"), [
    ("loki", "/loki/api/v1/", ["query", "query_range", "labels", "label/job/values"]),
    ("prometheus", "/api/v1/", ["query", "query_range", "series", "labels", "label/job/values"]),
])
def test_endpoint_allowlist(kind, prefix, paths):
    for path in paths:
        require_read_endpoint(kind, "GET", f"https://telemetry{prefix}{path}")
    for path in ["", "push", "query?query=up", "labels/../delete", "label/%2f/values"]:
        with pytest.raises(GuardRefusal, match="read_only"):
            require_read_endpoint(kind, "GET", f"https://telemetry{prefix}{path}")


def check_query(kind, query, range_s=1800):
    require_query(kind, query, range_s=range_s, max_range_s=configured_range(), max_indices=configured_indices())


@pytest.mark.parametrize(("kind", "query"), [
    ("loki", '{{job=~"{}"}} | severity_text=~"WARN|ERROR"'),
    ("prometheus", 'rate({{__name__=~"{}"}}[5m])'),
])
def test_parser_limits_distinct_selections(kind, query):
    check_query(kind, query.format("a|b|c|d|e|a"))
    with pytest.raises(GuardRefusal, match="index_cap_exceeded"):
        check_query(kind, query.format("a|b|c|d|e|f"))


def test_parser_deduplicates_selectors_across_expression():
    check_query("prometheus", "a or b or c or d or e or a")
    with pytest.raises(GuardRefusal, match="index_cap_exceeded"):
        check_query("prometheus", "a or b or c or d or e or f")


@pytest.mark.parametrize(("kind", "query", "reason"), [
    ("loki", '{job=~".+"}', "unbounded_selector"),
    ("loki", "", "invalid_query"),
    ("loki", 'count_over_time({job="a"}[25h])', "range_exceeded"),
    ("prometheus", "up offset 25h", "range_exceeded"),
    ("prometheus", "up @ 1234", "invalid_query"),
])
def test_parser_refuses_unsafe_query(kind, query, reason):
    with pytest.raises(GuardRefusal, match=reason):
        check_query(kind, query)


def test_configured_range_and_index_cap(monkeypatch):
    monkeypatch.setenv("TOOLS_MAX_RANGE", "1h")
    monkeypatch.setenv("TOOLS_MAX_INDICES", "1")
    check_query("loki", '{job="a"}', range_s=3600)
    with pytest.raises(GuardRefusal, match="range_exceeded"):
        check_query("loki", '{job="a"}', range_s=3601)
    with pytest.raises(GuardRefusal, match="index_cap_exceeded"):
        check_query("loki", '{job=~"a|b"}')


def test_redaction_checks_empty_text_and_refuses_errors():
    def fail(_text):
        raise RuntimeError("not scanned")

    assert redact_for_forwarding("", lambda text: text) == ""
    assert redact_for_forwarding("secret", lambda _text: "[redacted]") == "[redacted]"
    with pytest.raises(GuardRefusal, match="redaction_unavailable"):
        redact_for_forwarding("secret", fail)
    with pytest.raises(GuardRefusal, match="redaction_unavailable"):
        redact_for_forwarding("secret", lambda _text: None)
