"""Unit tests for M09-09 Kubernetes connection, CA, TokenRequest, and namespace scope."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.kubernetes_connection import (
    KubernetesConfigError,
    KubernetesReadConnector,
    KubernetesScopeError,
    KubernetesTLSError,
    TokenRequestUnsupportedError,
    validate_config,
)

VALID_CA = "-----BEGIN CERTIFICATE-----\nVALID_CLUSTER_CA\n-----END CERTIFICATE-----"
WRONG_CA = "-----BEGIN CERTIFICATE-----\nWRONG_CA\n-----END CERTIFICATE-----"


def _make_connector(
    *,
    ca_pem: str = VALID_CA,
    token_request_supported: bool = True,
    static_token_ref: str | None = "k8s-static-tok",
    namespace_include_list: list[str] | None = None,
) -> tuple[KubernetesReadConnector, list[tuple[str, str | None, str]]]:
    reads: list[tuple[str, str | None, str]] = []
    secrets = {
        "k8s-ca": ca_pem,
        "k8s-static-tok": "static-fallback-bearer-token",
    }

    def verify_ca(_api_server: str, pem: str) -> None:
        if pem != VALID_CA:
            raise KubernetesTLSError("x509: certificate signed by unknown authority")

    def token_requester(ns: str, name: str, ttl: int) -> str:
        if not token_request_supported:
            raise TokenRequestUnsupportedError("404: TokenRequest API disabled")
        return f"minted-sa-token:{ns}/{name}:{ttl}"

    def reader(resource: str, namespace: str | None, token: str) -> dict[str, Any]:
        reads.append((resource, namespace, token))
        return {"resource": resource, "namespace": namespace, "items": []}

    conn = KubernetesReadConnector(
        {
            "cluster": "prod-eu-1",
            "api_server": "https://k8s.prod-eu-1.internal:6443",
            "ca_secret_ref": "k8s-ca",
            "service_account": {"namespace": "cinipal", "name": "cinipal-reader"},
            "namespace_include_list": namespace_include_list or [],
            "static_token_secret_ref": static_token_ref,
            "environment": "prod",
        },
        secret_provider=lambda ref: secrets.get(ref, ""),
        verify_ca=verify_ca,
        token_requester=token_requester,
        reader=reader,
    )
    return conn, reads


def test_wrong_ca_fails_health_and_sends_no_read():
    conn, reads = _make_connector(ca_pem=WRONG_CA)
    with pytest.raises(KubernetesTLSError):
        conn.health()
    with pytest.raises(KubernetesTLSError):
        conn.read("pods", namespace="payments")
    assert reads == []


def test_insecure_skip_verify_is_rejected():
    with pytest.raises(KubernetesConfigError):
        validate_config(
            {
                "cluster": "prod-eu-1",
                "api_server": "https://k8s.internal:6443",
                "ca_secret_ref": "k8s-ca",
                "service_account": {"namespace": "cinipal", "name": "reader"},
                "insecure_skip_tls_verify": True,
                "environment": "prod",
            }
        )


def test_token_request_default_and_static_fallback_only_when_unsupported():
    conn, reads = _make_connector(token_request_supported=True)
    h = conn.health()
    assert h["auth_mode"] == "token_request"
    assert h["fallback_reason"] is None
    conn.read("pods", namespace="payments")
    assert reads[0][2].startswith("minted-sa-token:cinipal/cinipal-reader:")

    conn_fb, reads_fb = _make_connector(token_request_supported=False)
    h_fb = conn_fb.health()
    assert h_fb["auth_mode"] == "static_fallback"
    assert "TokenRequest" in (h_fb["fallback_reason"] or "")
    conn_fb.read("pods", namespace="payments")
    assert reads_fb[0][2] == "static-fallback-bearer-token"


def test_cluster_mismatch_is_refused():
    conn, reads = _make_connector()
    with pytest.raises(KubernetesScopeError):
        conn.read("pods", namespace="payments", cluster="staging-us-1")
    assert reads == []


def test_namespace_include_list_and_empty_list_behaviour():
    # Empty include list -> all namespaces allowed
    conn_all, reads_all = _make_connector(namespace_include_list=[])
    conn_all.read("pods", namespace="payments")
    conn_all.read("pods", namespace="orders")
    assert len(reads_all) == 2

    # Non-empty include list -> unlisted namespace refused; cluster-scoped still allowed
    conn_scoped, reads_scoped = _make_connector(namespace_include_list=["payments"])
    conn_scoped.read("pods", namespace="payments")
    conn_scoped.read("nodes")
    with pytest.raises(KubernetesScopeError):
        conn_scoped.read("pods", namespace="kube-system")
    assert len(reads_scoped) == 2


@pytest.mark.parametrize("forbidden", ["secrets", "pods/exec", "pods/portforward", "pods/attach", "*"])
def test_forbidden_resources_are_never_requested(forbidden: str):
    conn, reads = _make_connector()
    with pytest.raises(KubernetesScopeError):
        conn.read(forbidden, namespace="payments")
    assert reads == []
