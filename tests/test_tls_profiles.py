"""M17-02: Edge TLS 1.2+ config, outbound HTTPS enforcement, no repo private keys, dev profile checks."""

from __future__ import annotations

import re
import ssl
from pathlib import Path

import pytest

from gateway.http import (
    MIN_TLS_VERSION,
    EgressConfig,
    EgressDeniedError,
    EgressHTTPClient,
    build_tls_context,
    is_localhost,
)

REPO = Path(__file__).resolve().parent.parent
EDGE_DIR = REPO / "deploy" / "edge"
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict]] = []

    def __call__(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        return {"ok": True}


# ------------------------------------------------------------------ 1. Edge proxy TLS config


@pytest.mark.parametrize("filename", ["Caddyfile", "Caddyfile.acme"])
def test_edge_caddyfile_enforces_tls12_minimum_and_modern_ciphers(filename: str):
    text = (EDGE_DIR / filename).read_text(encoding="utf-8")
    assert "protocols tls1.2 tls1.3" in text
    assert "tls1.0" not in text
    assert "tls1.1" not in text
    assert "ciphers " in text
    assert "GCM" in text or "POLY1305" in text
    assert "reverse_proxy web:3100" in text
    assert "reverse_proxy connector:8070" in text
    assert "method POST\n\t\tpath /gateway/hooks/channel-join" in text
    assert "handle_path /gateway/*" not in text


def test_edge_compose_reads_certs_from_mounted_secret_and_is_hardened():
    text = (EDGE_DIR / "compose.yml").read_text(encoding="utf-8")
    assert "/run/secrets/tls:ro" in text
    assert "cap_drop:" in text
    assert "- ALL" in text
    assert "no-new-privileges:true" in text
    assert "read_only: true" in text
    assert "443:443" in text


# ------------------------------------------------------------------ 2. Gateway outbound TLS 1.2+


def test_build_tls_context_requires_tls_1_2_minimum():
    ctx = build_tls_context()
    assert MIN_TLS_VERSION == ssl.TLSVersion.TLSv1_2
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2


def test_client_rejects_weak_ssl_context():
    weak = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    weak.check_hostname = False
    weak.verify_mode = ssl.CERT_NONE
    weak.minimum_version = ssl.TLSVersion.TLSv1_1
    with pytest.raises(ValueError, match="TLS 1.2"):
        EgressHTTPClient(EgressConfig(("api.example.com",)), ssl_context=weak)


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.com/v1/query",
        "http://slack.com/api/auth.test",
        "http://10.0.0.8/healthz",
        "http://8.8.8.8/",
    ],
)
def test_outbound_client_refuses_plain_http_to_non_localhost(url: str):
    transport = FakeTransport()
    client = EgressHTTPClient(
        EgressConfig(("api.example.com", "slack.com", "10.0.0.8", "8.8.8.8")),
        transport=transport,
    )
    with pytest.raises(EgressDeniedError, match="plain http is refused"):
        client.get(url)
    assert transport.calls == []
    assert client.events[-1]["type"] == "egress_refused"


def test_outbound_client_refuses_plain_http_even_with_allow_all_domains():
    transport = FakeTransport()
    client = EgressHTTPClient(
        EgressConfig((), allow_all_domains=True),
        transport=transport,
    )
    with pytest.raises(EgressDeniedError, match="plain http is refused"):
        client.get("http://external.example.com/")
    assert transport.calls == []


@pytest.mark.parametrize(
    ("pattern", "url"),
    [
        ("localhost", "http://localhost:8070/healthz"),
        ("127.0.0.1", "http://127.0.0.1:3100/api/health"),
        ("[::1]", "http://[::1]:8070/healthz"),
        ("api.example.com", "https://api.example.com/v1/query"),
    ],
)
def test_outbound_client_allows_https_and_localhost_http(pattern: str, url: str):
    transport = FakeTransport()
    client = EgressHTTPClient(EgressConfig((pattern,)), transport=transport)
    assert client.get(url) == {"ok": True}
    assert len(transport.calls) == 1


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("localhost", True),
        ("LOCALHOST.", True),
        ("127.0.0.1", True),
        ("127.0.1.5", True),
        ("::1", True),
        ("[::1]", True),
        ("10.0.0.1", False),
        ("example.com", False),
        ("localhost.evil.com", False),
    ],
)
def test_is_localhost(host: str, expected: bool):
    assert is_localhost(host) is expected


# ------------------------------------------------------------------ 3. No private keys in repo


def test_no_private_keys_committed_in_repo():
    scan_dirs = [
        REPO / "deploy",
        REPO / "gateway",
        REPO / "connector",
        REPO / "control",
        REPO / "demo",
        REPO / "standin",
        REPO / "agent",
        REPO / "scripts",
    ]
    found: list[str] = []
    for base in scan_dirs:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix in {".png", ".jpg", ".ico", ".woff", ".woff2", ".tar", ".gz"}:
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if PRIVATE_KEY_RE.search(content):
                found.append(str(path.relative_to(REPO)))
    assert found == [], f"Private key material found in repository files: {found}"


# ------------------------------------------------------------------ 4. Dev profile & deploy target


def test_dev_compose_profile_is_labelled_plain_http_and_not_used_by_deploy():
    compose_text = (REPO / "docker-compose.yml").read_text(encoding="utf-8").lower()
    assert "dev-only" in compose_text
    assert "plain http" in compose_text

    makefile_text = (REPO / "Makefile").read_text(encoding="utf-8")
    deploy_block = re.search(r"^deploy:\n((?:\t.*\n)+)", makefile_text, re.M)
    assert deploy_block is not None
    assert "web-mock" not in deploy_block.group(1)
    assert "dev" not in deploy_block.group(1).lower()

    deploy_doc = (REPO / "docs" / "deploy.md").read_text(encoding="utf-8")
    assert "Caddy" in deploy_doc
    assert "tls1.2" in deploy_doc
    assert "scripts/tls_check.py" in deploy_doc
