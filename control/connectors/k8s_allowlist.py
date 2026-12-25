"""Kubernetes read-only verb, resource, and kubectl command allowlist (M09-10).

Covers:
- REQ-DEP-213 / REQ-GOV-038: Refuses write verbs, `secrets`, `pods/exec`, `pods/portforward`,
  `pods/attach`, wildcards, and impersonation before any API call.
- REQ-INT-073: Accepts only documented read-only kubectl operations parsed without a shell;
  rejects mutating, streaming, piped, redirected, chained, or impersonated commands.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ALLOWLIST_PATH = Path(__file__).resolve().parents[2] / "deploy" / "k8s" / "k8s-readonly-allowlist.yaml"

_SHELL_METACHARS: tuple[str, ...] = ("|", ">", "<", ";", "&&", "||", "`", "$(", "\n", "\r")
_FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--watch",
    "--watch-only",
    "-w",
    "-f",
    "--follow",
    "--as",
    "--as-group",
    "--as-uid",
)


class K8sAllowlistError(PermissionError):
    """Raised when a Kubernetes API request or kubectl command violates the read-only allowlist."""


@dataclass(frozen=True)
class ParsedKubectlCommand:
    verb: str
    resource: str | None
    namespace: str | None
    args: tuple[str, ...]


def load_allowlist(path: Path = ALLOWLIST_PATH) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise K8sAllowlistError("allowlist YAML must be a mapping")
    for key in ("api_verbs", "kubectl_read_verbs"):
        entries = data.get(key) or []
        for entry in entries:
            if not isinstance(entry, dict) or not str(entry.get("verb") or "").strip():
                raise K8sAllowlistError(f"malformed entry in {key}")
            if not str(entry.get("review_tag") or "").strip():
                raise K8sAllowlistError(
                    f"verb {entry.get('verb')!r} in {key} is missing required review_tag"
                )
    return data


def validate_k8s_request(
    *,
    verb: str,
    resource: str,
    api_group: str = "",
    namespace: str | None = None,
    allowlist_path: Path = ALLOWLIST_PATH,
) -> dict[str, Any]:
    """Validate a typed Kubernetes API request against the single-source YAML allowlist."""
    al = load_allowlist(allowlist_path)
    allowed_verbs = {e["verb"].strip().lower() for e in al["api_verbs"]}
    denied_resources = {str(r).strip().lower() for r in al["denied_resources"]}

    for field_name, value in (
        ("verb", verb),
        ("resource", resource),
        ("api_group", api_group),
        ("namespace", namespace or ""),
    ):
        if "*" in str(value):
            raise K8sAllowlistError(
                f"wildcard in {field_name} ({value!r}) is refused (REQ-DEP-213)"
            )

    norm_verb = (verb or "").strip().lower()
    norm_res = (resource or "").strip().lower()

    if norm_verb not in allowed_verbs:
        raise K8sAllowlistError(
            f"verb {verb!r} is refused; only {sorted(allowed_verbs)} are allowed (REQ-GOV-038)"
        )
    if not norm_res or norm_res in denied_resources:
        raise K8sAllowlistError(
            f"resource {resource!r} is forbidden by read-only allowlist (REQ-DEP-213)"
        )

    return {
        "verb": norm_verb,
        "resource": norm_res,
        "api_group": api_group,
        "namespace": namespace,
    }


def parse_readonly_kubectl(
    command: str,
    *,
    allowlist_path: Path = ALLOWLIST_PATH,
) -> ParsedKubectlCommand:
    """Parse a read-only kubectl command without a shell and validate every token (REQ-INT-073)."""
    raw = (command or "").strip()
    if not raw:
        raise K8sAllowlistError("empty command is refused (REQ-INT-073)")

    for meta in _SHELL_METACHARS:
        if meta in raw:
            raise K8sAllowlistError(
                f"shell operator/metacharacter {meta!r} is refused (REQ-INT-073)"
            )

    try:
        tokens = shlex.split(raw)
    except ValueError as exc:
        raise K8sAllowlistError(f"invalid command syntax: {exc}") from None

    if not tokens:
        raise K8sAllowlistError("empty command is refused (REQ-INT-073)")
    if tokens[0] == "kubectl":
        tokens = tokens[1:]
    if not tokens:
        raise K8sAllowlistError("missing kubectl subcommand (REQ-INT-073)")

    al = load_allowlist(allowlist_path)
    allowed_kubectl = {e["verb"].strip().lower() for e in al["kubectl_read_verbs"]}
    denied_resources = {str(r).strip().lower() for r in al["denied_resources"]}

    verb = tokens[0].lower()
    if verb not in allowed_kubectl:
        raise K8sAllowlistError(
            f"kubectl verb {verb!r} is not in documented read-only verbs {sorted(allowed_kubectl)} (REQ-INT-073)"
        )

    rest = tokens[1:]
    namespace: str | None = None
    has_logs_limit = False
    positional: list[str] = []

    i = 0
    while i < len(rest):
        tok = rest[i]
        if "*" in tok:
            raise K8sAllowlistError(f"wildcard argument {tok!r} is refused (REQ-DEP-213)")
        flag_base = tok.split("=", 1)[0]
        if flag_base in _FORBIDDEN_FLAGS:
            raise K8sAllowlistError(
                f"flag {flag_base!r} (streaming/watch/impersonation) is refused (REQ-INT-073)"
            )
        if flag_base in ("-n", "--namespace"):
            if "=" in tok:
                namespace = tok.split("=", 1)[1]
            elif i + 1 < len(rest):
                i += 1
                namespace = rest[i]
                if "*" in namespace:
                    raise K8sAllowlistError(f"wildcard namespace {namespace!r} is refused (REQ-DEP-213)")
            i += 1
            continue
        if flag_base in ("--tail", "--since", "--since-time"):
            has_logs_limit = True
            if "=" not in tok and i + 1 < len(rest):
                i += 1
            i += 1
            continue
        if tok.startswith("-"):
            i += 1
            continue
        positional.append(tok)
        i += 1

    resource = positional[0].lower() if positional else None
    if resource and resource in denied_resources:
        raise K8sAllowlistError(f"resource {resource!r} is forbidden (REQ-DEP-213)")
    if verb == "logs" and not has_logs_limit:
        raise K8sAllowlistError("kubectl logs requires a --tail or --since limit (REQ-INT-073)")

    return ParsedKubectlCommand(
        verb=verb,
        resource=resource,
        namespace=namespace,
        args=tuple(rest),
    )
