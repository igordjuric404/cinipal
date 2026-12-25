"""Manifest test for M09-09 reader ClusterRole (REQ-INT-245, REQ-KNW-171)."""

from __future__ import annotations

from pathlib import Path

import yaml

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "deploy" / "k8s" / "cinipal-reader-clusterrole.yaml"
ALLOWED_VERBS = {"get", "list", "watch"}
FORBIDDEN_RESOURCES = {"secrets", "pods/exec", "pods/portforward", "pods/attach"}


def test_reader_clusterrole_grants_only_get_list_watch_and_no_forbidden_resources():
    doc = yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert doc["kind"] == "ClusterRole"
    assert doc["metadata"]["name"] == "cinipal-reader"
    rules = doc["rules"]
    assert len(rules) >= 1

    for rule in rules:
        verbs = set(rule["verbs"])
        assert verbs <= ALLOWED_VERBS, f"unexpected verbs in ClusterRole: {verbs - ALLOWED_VERBS}"
        assert "*" not in verbs

        api_groups = rule["apiGroups"]
        assert "*" not in api_groups

        resources = set(rule["resources"])
        assert "*" not in resources
        assert resources.isdisjoint(FORBIDDEN_RESOURCES), (
            f"forbidden resources in ClusterRole: {resources & FORBIDDEN_RESOURCES}"
        )
