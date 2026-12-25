"""Kubernetes read-only connection, CA verification, TokenRequest auth, and namespace scope (M09-09).

Covers:
- REQ-DEP-081: Verify API server certificate against `ca_secret_ref`; no insecure-skip-verify.
- REQ-INT-104: Bound to one cluster per connection.
- REQ-INT-246: ServiceAccount TokenRequest by default; static bearer token fallback only when
  TokenRequest is unsupported (with recorded reason).
- REQ-INT-245 / REQ-KNW-171: Authoritative reader ClusterRole grants only `get`, `list`, `watch`.
- REQ-KNW-184 / REQ-INT-085: Watch/read all namespaces when `namespace_include_list` is empty;
  restrict namespaced reads to `namespace_include_list` when non-empty.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

ALLOWED_RBAC_VERBS: frozenset[str] = frozenset({"get", "list", "watch"})
FORBIDDEN_RESOURCES: frozenset[str] = frozenset({
    "secrets",
    "pods/exec",
    "pods/portforward",
    "pods/attach",
})
CLUSTER_SCOPED_RESOURCES: frozenset[str] = frozenset({"nodes", "namespaces"})


class KubernetesConfigError(ValueError):
    """Raised on invalid Kubernetes connector configuration."""


class KubernetesTLSError(ConnectionError):
    """Raised when the API server certificate fails verification against `ca_secret_ref`."""


class KubernetesScopeError(PermissionError):
    """Raised on cluster mismatch, unlisted namespace, or forbidden resource."""


class TokenRequestUnsupportedError(RuntimeError):
    """Raised by the TokenRequest transport when the cluster API server does not support TokenRequest."""


@dataclass(frozen=True)
class KubernetesToolSpec:
    name: str
    description: str
    resource: str
    read_only: bool = True


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["cluster", "api_server", "ca_secret_ref", "service_account", "environment"],
        "properties": {
            "cluster": {"type": "string", "minLength": 1},
            "api_server": {"type": "string", "minLength": 8},
            "ca_secret_ref": {"type": "string", "minLength": 1},
            "service_account": {
                "type": "object",
                "additionalProperties": False,
                "required": ["namespace", "name"],
                "properties": {
                    "namespace": {"type": "string", "minLength": 1},
                    "name": {"type": "string", "minLength": 1},
                },
            },
            "namespace_include_list": {"type": "array", "items": {"type": "string"}},
            "static_token_secret_ref": {"type": ["string", "null"]},
            "environment": {"type": "string", "minLength": 1},
        },
    }


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        raise KubernetesConfigError("Kubernetes config must be a mapping")
    for k in cfg:
        if "insecure" in str(k).lower() or "skip_verify" in str(k).lower():
            raise KubernetesConfigError(
                f"TLS verification cannot be disabled ({k!r} is forbidden; REQ-DEP-081)"
            )
    cluster = str(cfg.get("cluster") or "").strip()
    api_server = str(cfg.get("api_server") or "").strip()
    ca_secret_ref = str(cfg.get("ca_secret_ref") or "").strip()
    environment = str(cfg.get("environment") or "").strip()
    sa = cfg.get("service_account")
    if not cluster or not api_server or not ca_secret_ref or not environment:
        raise KubernetesConfigError("cluster, api_server, ca_secret_ref, and environment are required")
    if not api_server.startswith("https://"):
        raise KubernetesConfigError("api_server must use https:// (REQ-DEP-081)")
    if not isinstance(sa, dict) or not str(sa.get("namespace") or "").strip() or not str(sa.get("name") or "").strip():
        raise KubernetesConfigError("service_account must specify non-empty namespace and name")

    include_list = [str(ns).strip() for ns in (cfg.get("namespace_include_list") or []) if str(ns).strip()]
    static_ref = str(cfg.get("static_token_secret_ref") or "").strip() or None
    return {
        "cluster": cluster,
        "api_server": api_server.rstrip("/"),
        "ca_secret_ref": ca_secret_ref,
        "service_account": {"namespace": str(sa["namespace"]).strip(), "name": str(sa["name"]).strip()},
        "namespace_include_list": include_list,
        "static_token_secret_ref": static_ref,
        "environment": environment,
    }


class KubernetesReadConnector:
    """One-cluster read-only Kubernetes connector with CA validation and TokenRequest auth."""

    plugin_type = "kubernetes"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        secret_provider: Callable[[str], str],
        verify_ca: Callable[[str, str], None],
        token_requester: Callable[[str, str, int], str],
        reader: Callable[[str, str | None, str], Any],
        token_ttl_seconds: int = 900,
    ) -> None:
        self.config = validate_config(config)
        self._secret_provider = secret_provider
        self._verify_ca = verify_ca
        self._token_requester = token_requester
        self._reader = reader
        self._token_ttl_seconds = token_ttl_seconds
        self.auth_mode: str = "uninitialized"
        self.fallback_reason: str | None = None

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[KubernetesToolSpec]:
        return [
            KubernetesToolSpec("k8s_list_pods", "List pods in allowed namespaces.", "pods"),
            KubernetesToolSpec("k8s_list_events", "List events in allowed namespaces.", "events"),
            KubernetesToolSpec("k8s_list_deployments", "List deployments in allowed namespaces.", "deployments"),
            KubernetesToolSpec("k8s_list_nodes", "List cluster nodes.", "nodes"),
        ]

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _check_ca(self) -> None:
        ca_pem = (self._secret_provider(self.config["ca_secret_ref"]) or "").strip()
        if not ca_pem:
            raise KubernetesTLSError("missing CA bundle from ca_secret_ref (REQ-DEP-081)")
        try:
            self._verify_ca(self.config["api_server"], ca_pem)
        except KubernetesTLSError:
            raise
        except Exception as exc:
            raise KubernetesTLSError(f"API server TLS verification failed: {exc} (REQ-DEP-081)") from None

    def _acquire_token(self) -> str:
        sa = self.config["service_account"]
        try:
            tok = self._token_requester(sa["namespace"], sa["name"], self._token_ttl_seconds)
            if not tok:
                raise RuntimeError("TokenRequest returned empty token")
            self.auth_mode = "token_request"
            self.fallback_reason = None
            return tok
        except TokenRequestUnsupportedError as exc:
            static_ref = self.config["static_token_secret_ref"]
            if not static_ref:
                raise KubernetesConfigError(
                    "TokenRequest is unsupported and no static_token_secret_ref is configured (REQ-INT-246)"
                ) from None
            tok = (self._secret_provider(static_ref) or "").strip()
            if not tok:
                raise KubernetesConfigError("static_token_secret_ref resolved to an empty token (REQ-INT-246)") from None
            self.auth_mode = "static_fallback"
            self.fallback_reason = str(exc) or "TokenRequest unsupported by API server"
            return tok

    def health(self) -> dict[str, Any]:
        self._check_ca()
        self._acquire_token()
        return {
            "ok": True,
            "cluster": self.config["cluster"],
            "auth_mode": self.auth_mode,
            "fallback_reason": self.fallback_reason,
            "namespace_scope": self.config["namespace_include_list"] or ["*"],
        }

    def read(self, resource: str, *, namespace: str | None = None, cluster: str | None = None) -> Any:
        target_cluster = cluster or self.config["cluster"]
        if target_cluster != self.config["cluster"]:
            raise KubernetesScopeError(
                f"cluster mismatch: connection is bound to {self.config['cluster']!r}, not {target_cluster!r} (REQ-INT-104)"
            )
        norm_res = resource.strip().lower()
        if norm_res in FORBIDDEN_RESOURCES or "*" in norm_res:
            raise KubernetesScopeError(f"resource {resource!r} is forbidden (REQ-DEP-213)")

        include_list = self.config["namespace_include_list"]
        if norm_res not in CLUSTER_SCOPED_RESOURCES and include_list:
            if not namespace or namespace not in include_list:
                raise KubernetesScopeError(
                    f"namespace {namespace!r} is not in namespace_include_list {include_list!r} (REQ-INT-085)"
                )

        self._check_ca()
        token = self._acquire_token()
        return self._reader(norm_res, namespace, token)
