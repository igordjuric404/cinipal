"""Unit tests for M09-10 Kubernetes read-only verb & resource allowlist."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from control.connectors.k8s_allowlist import (
    ALLOWLIST_PATH,
    K8sAllowlistError,
    load_allowlist,
    parse_readonly_kubectl,
    validate_k8s_request,
)


@pytest.fixture(autouse=True)
def _forbid_subprocess(monkeypatch):
    def _boom(*_args, **_kwargs):
        raise AssertionError("subprocess must never be invoked by the k8s allowlist")

    monkeypatch.setattr(subprocess, "run", _boom)
    monkeypatch.setattr(subprocess, "Popen", _boom)


@pytest.mark.parametrize("bad_verb", ["create", "update", "patch", "delete", "exec", "portforward", "impersonate"])
def test_mutating_or_exec_verbs_are_refused(bad_verb: str):
    with pytest.raises(K8sAllowlistError):
        validate_k8s_request(verb=bad_verb, resource="pods", namespace="payments")


@pytest.mark.parametrize("bad_resource", ["secrets", "secret", "pods/exec", "pods/portforward", "pods/attach"])
def test_forbidden_resources_are_refused(bad_resource: str):
    with pytest.raises(K8sAllowlistError):
        validate_k8s_request(verb="get", resource=bad_resource, namespace="payments")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"verb": "*", "resource": "pods"},
        {"verb": "get", "resource": "*"},
        {"verb": "get", "resource": "pods", "api_group": "*"},
        {"verb": "get", "resource": "pods", "namespace": "*"},
    ],
)
def test_wildcards_in_any_field_are_refused(kwargs: dict):
    with pytest.raises(K8sAllowlistError):
        validate_k8s_request(**kwargs)


@pytest.mark.parametrize(
    "bad_cmd",
    [
        "get pods -n payments | grep web",
        "get pods > /tmp/out",
        "get pods; delete pod web-1",
        "get pods && delete pod web-1",
        "get pods $(whoami)",
        "get pods `whoami`",
        "get pods -n payments --watch",
        "logs web-1 -n payments -f --tail=10",
        "get pods --as=system:admin",
        "get secrets -n payments",
        "delete pod web-1 -n payments",
        "exec -it web-1 -- sh",
        "logs web-1 -n payments",  # missing --tail / --since
    ],
)
def test_disallowed_kubectl_commands_are_refused(bad_cmd: str):
    with pytest.raises(K8sAllowlistError):
        parse_readonly_kubectl(bad_cmd)


def test_documented_read_commands_are_allowed_and_parsed():
    parsed = parse_readonly_kubectl("get pods -n payments")
    assert parsed.verb == "get"
    assert parsed.resource == "pods"
    assert parsed.namespace == "payments"

    logs_cmd = parse_readonly_kubectl("kubectl logs web-1 -n payments --tail=50")
    assert logs_cmd.verb == "logs"
    assert logs_cmd.namespace == "payments"

    ver_cmd = parse_readonly_kubectl("version")
    assert ver_cmd.verb == "version"


def test_allowlist_yaml_requires_review_tag_on_every_verb(tmp_path: Path):
    # Repo allowlist passes
    al = load_allowlist(ALLOWLIST_PATH)
    assert {e["verb"] for e in al["api_verbs"]} == {"get", "list", "watch"}

    # Adding a verb without a review_tag must fail
    tampered = yaml.safe_load(ALLOWLIST_PATH.read_text(encoding="utf-8"))
    tampered["api_verbs"].append({"verb": "patch"})
    bad_file = tmp_path / "tampered.yaml"
    bad_file.write_text(yaml.safe_dump(tampered), encoding="utf-8")
    with pytest.raises(K8sAllowlistError, match="review_tag"):
        load_allowlist(bad_file)
