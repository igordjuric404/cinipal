"""Elasticsearch Cloud connection keys (M18-01, REQ-INT-199, REQ-INT-200).

Defines credential validation and health checks for the two Elasticsearch Cloud
connection modes:
- ``encoded_read_key`` (REQ-INT-199): base64-encoded ``id:api_key`` plus a role
  descriptor granting only ``monitor`` cluster privilege and ``read`` index
  privilege on allowed index patterns; rejects write, manage, or cross-cluster
  privileges (naming the rejected privilege).
- ``user_key`` (REQ-INT-200): user API key; rejects any key whose type or name
  marks it as cross-cluster.

Secrets are resolved from an injected secret store / provider and redacted from
all error messages and health output (via ``connector.app.messages.redact`` and
explicit raw-key stripping).
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import httpx

PLUGIN_TYPE = "elasticsearch_cloud"

CREDENTIAL_KINDS: frozenset[str] = frozenset({"encoded_read_key", "user_key"})
ALLOWED_CLUSTER_PRIVILEGES: frozenset[str] = frozenset({"monitor"})
ALLOWED_INDEX_PRIVILEGES: frozenset[str] = frozenset({"read"})
_CROSS_CLUSTER_MARKERS: tuple[str, ...] = ("cross_cluster", "cross-cluster", "crosscluster")
_SECRET_TOKEN_RE = re.compile(
    r"(?:ApiKey\s+[A-Za-z0-9+/=_-]{8,}|Bearer\s+\S+|xox[baprs]-[A-Za-z0-9-]+|sk-[A-Za-z0-9_-]{12,})",
    re.IGNORECASE,
)


class ElasticsearchCloudConfigError(ValueError):
    """Raised when an Elasticsearch Cloud connection or credential fails validation."""


def _scrub(text: str, *secrets: str) -> str:
    cleaned = _SECRET_TOKEN_RE.sub("[REDACTED]", text)
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["org_id", "secret_ref", "credential"],
        "properties": {
            "org_id": {"type": "string", "minLength": 1},
            "cloud_id": {"type": "string", "minLength": 1},
            "endpoint": {"type": "string", "minLength": 1},
            "secret_ref": {"type": "string", "minLength": 1},
            "credential": {
                "type": "object",
                "required": ["kind"],
                "properties": {
                    "kind": {"type": "string", "enum": sorted(CREDENTIAL_KINDS)},
                    "role_descriptor": {"type": "object"},
                    "key_type": {"type": "string"},
                    "key_name": {"type": "string"},
                },
            },
        },
    }


def validate_encoded_api_key(encoded_key: str) -> tuple[str, str]:
    """Validate that ``encoded_key`` is base64(``id:api_key``) without leaking the key."""
    if not isinstance(encoded_key, str) or not encoded_key.strip():
        raise ElasticsearchCloudConfigError("encoded_read_key must be a non-empty base64 string")
    raw = encoded_key.strip()
    if ":" in raw or " " in raw:
        raise ElasticsearchCloudConfigError(
            "encoded_read_key must be base64-encoded (raw id:api_key is not allowed)"
        )
    try:
        decoded_bytes = base64.b64decode(raw.encode("ascii"), validate=True)
        decoded = decoded_bytes.decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError, binascii.Error) as exc:
        raise ElasticsearchCloudConfigError(
            "encoded_read_key is not valid base64-encoded id:api_key"
        ) from exc
    if ":" not in decoded:
        raise ElasticsearchCloudConfigError(
            "encoded_read_key must decode to 'id:api_key'"
        )
    key_id, api_key = decoded.split(":", 1)
    if not key_id.strip() or not api_key.strip():
        raise ElasticsearchCloudConfigError(
            "encoded_read_key must contain non-empty id and api_key"
        )
    return key_id.strip(), api_key.strip()


def validate_role_descriptor(descriptor: Mapping[str, Any] | str) -> dict[str, Any]:
    """Validate an Elasticsearch API-key role descriptor for REQ-INT-199.

    Only ``monitor`` cluster privilege and ``read`` index privilege are allowed.
    Any write, manage, all, or cross-cluster privilege is rejected with the
    offending privilege named.
    """
    if isinstance(descriptor, str):
        try:
            parsed = json.loads(descriptor)
        except json.JSONDecodeError as exc:
            raise ElasticsearchCloudConfigError("role_descriptor must be valid JSON") from exc
    elif isinstance(descriptor, Mapping):
        parsed = dict(descriptor)
    else:
        raise ElasticsearchCloudConfigError("role_descriptor must be a JSON object")

    if not parsed:
        raise ElasticsearchCloudConfigError("role_descriptor must define at least one role")

    # Support either {role_name: {cluster: [...], indices: [...]}} or a single role object
    roles: dict[str, Mapping[str, Any]]
    if "cluster" in parsed or "indices" in parsed or "remote_indices" in parsed or "remote_cluster" in parsed:
        roles = {"default": parsed}
    else:
        roles = {str(k): v for k, v in parsed.items() if isinstance(v, Mapping)}
        if not roles:
            raise ElasticsearchCloudConfigError("role_descriptor must contain role definitions")

    granted_cluster: set[str] = set()
    granted_index_privs: set[str] = set()
    allowed_patterns: list[str] = []

    for _role_name, role in roles.items():
        if role.get("remote_cluster") or role.get("remote_indices"):
            raise ElasticsearchCloudConfigError(
                "role_descriptor contains forbidden privilege: cross_cluster"
            )

        for priv in role.get("cluster", ()):
            p = str(priv).strip().lower()
            if not p:
                continue
            if p not in ALLOWED_CLUSTER_PRIVILEGES:
                raise ElasticsearchCloudConfigError(
                    f"role_descriptor contains forbidden cluster privilege: {priv}"
                )
            granted_cluster.add(p)

        for idx_entry in role.get("indices", ()):
            if not isinstance(idx_entry, Mapping):
                raise ElasticsearchCloudConfigError("indices entry must be an object")
            names = [str(n).strip() for n in idx_entry.get("names", ()) if str(n).strip()]
            for n in names:
                if ":" in n:
                    raise ElasticsearchCloudConfigError(
                        f"role_descriptor contains forbidden cross-cluster index pattern: {n}"
                    )
            allowed_patterns.extend(names)
            for priv in idx_entry.get("privileges", ()):
                p = str(priv).strip().lower()
                if not p:
                    continue
                if p not in ALLOWED_INDEX_PRIVILEGES:
                    raise ElasticsearchCloudConfigError(
                        f"role_descriptor contains forbidden index privilege: {priv}"
                    )
                granted_index_privs.add(p)

    if "monitor" not in granted_cluster:
        raise ElasticsearchCloudConfigError(
            "role_descriptor must grant 'monitor' cluster privilege"
        )
    if "read" not in granted_index_privs or not allowed_patterns:
        raise ElasticsearchCloudConfigError(
            "role_descriptor must grant 'read' index privilege on allowed index patterns"
        )

    return {
        "cluster": sorted(granted_cluster),
        "index_privileges": sorted(granted_index_privs),
        "index_patterns": sorted(set(allowed_patterns)),
    }


def validate_user_key(
    api_key: str,
    *,
    key_type: str = "rest",
    key_name: str = "",
) -> None:
    """Validate a Traversal-style user API key (REQ-INT-200).

    Rejects any key whose type or name marks it as cross-cluster.
    """
    if not isinstance(api_key, str) or not api_key.strip():
        raise ElasticsearchCloudConfigError("user_key must be a non-empty string")
    type_norm = (key_type or "").strip().lower()
    name_norm = (key_name or "").strip().lower()
    for marker in _CROSS_CLUSTER_MARKERS:
        if marker in type_norm:
            raise ElasticsearchCloudConfigError(
                f"cross-cluster API keys are not allowed (key_type={key_type!r})"
            )
        if marker in name_norm:
            raise ElasticsearchCloudConfigError(
                f"cross-cluster API keys are not allowed (key_name={key_name!r})"
            )


@dataclass(frozen=True)
class ElasticsearchCloudHealth:
    ok: bool
    org_id: str
    credential_kind: str
    cluster_name: str = ""
    granted_privileges: dict[str, Any] | None = None
    error: str = ""


class ElasticsearchCloudConnector:
    """M02-compatible Elasticsearch Cloud connector (M18-01)."""

    plugin_type = PLUGIN_TYPE

    def __init__(
        self,
        *,
        org_id: str,
        secret_ref: str,
        credential: Mapping[str, Any],
        secret_provider: Callable[[str], str],
        endpoint: str = "",
        cloud_id: str = "",
        transport: httpx.BaseTransport | None = None,
        timeout_s: float = 10.0,
    ) -> None:
        if not org_id or not org_id.strip():
            raise ElasticsearchCloudConfigError("org_id is required")
        if not secret_ref or not secret_ref.strip():
            raise ElasticsearchCloudConfigError("secret_ref is required")
        if not (endpoint.strip() or cloud_id.strip()):
            raise ElasticsearchCloudConfigError("either cloud_id or endpoint is required")

        kind = str(credential.get("kind", "")).strip()
        if kind not in CREDENTIAL_KINDS:
            raise ElasticsearchCloudConfigError(
                f"credential.kind must be one of {sorted(CREDENTIAL_KINDS)}"
            )

        self.org_id = org_id.strip()
        self.secret_ref = secret_ref.strip()
        self.endpoint = endpoint.strip().rstrip("/")
        self.cloud_id = cloud_id.strip()
        self.credential = dict(credential)
        self.credential_kind = kind
        self._secret_provider = secret_provider
        self._transport = transport
        self._timeout_s = timeout_s
        self._granted_privileges: dict[str, Any] = {}

        # Validate credential immediately using secret from the M02 credential store.
        raw_secret = self._get_secret()
        try:
            if kind == "encoded_read_key":
                validate_encoded_api_key(raw_secret)
                descriptor = credential.get("role_descriptor")
                if descriptor is None:
                    raise ElasticsearchCloudConfigError(
                        "encoded_read_key requires credential.role_descriptor"
                    )
                self._granted_privileges = validate_role_descriptor(descriptor)
            else:
                validate_user_key(
                    raw_secret,
                    key_type=str(credential.get("key_type", "rest")),
                    key_name=str(credential.get("key_name", "")),
                )
                self._granted_privileges = {
                    "key_type": str(credential.get("key_type", "rest")),
                    "mode": "user_key",
                }
        except ElasticsearchCloudConfigError as exc:
            raise ElasticsearchCloudConfigError(_scrub(str(exc), raw_secret)) from None

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    def _get_secret(self) -> str:
        val = self._secret_provider(self.secret_ref)
        if not isinstance(val, str) or not val.strip():
            raise ElasticsearchCloudConfigError(f"secret_ref {self.secret_ref!r} resolved to empty value")
        return val.strip()

    def _base_url(self) -> str:
        if self.endpoint:
            return self.endpoint
        # Cloud ID format: name:base64(host$es_uuid$kibana_uuid)
        _, _, payload = self.cloud_id.partition(":")
        try:
            decoded = base64.b64decode(payload).decode("utf-8")
            parts = decoded.split("$")
            if len(parts) >= 2 and parts[0] and parts[1]:
                return f"https://{parts[1]}.{parts[0]}"
        except Exception:
            pass
        return "https://elasticsearch.cloud.local"

    def health(self) -> ElasticsearchCloudHealth:
        """Call cluster info endpoint with the stored key and return secret-free status."""
        raw_secret = self._get_secret()
        headers = {"Authorization": f"ApiKey {raw_secret}", "Accept": "application/json"}
        try:
            with httpx.Client(
                base_url=self._base_url(),
                transport=self._transport,
                timeout=self._timeout_s,
            ) as client:
                resp = client.get("/", headers=headers)
            if resp.status_code >= 400:
                return ElasticsearchCloudHealth(
                    ok=False,
                    org_id=self.org_id,
                    credential_kind=self.credential_kind,
                    granted_privileges=dict(self._granted_privileges),
                    error=_scrub(f"cluster info HTTP {resp.status_code}: {resp.text}", raw_secret),
                )
            data = resp.json() if resp.content else {}
            cluster_name = _scrub(str(data.get("cluster_name", "")), raw_secret)
            return ElasticsearchCloudHealth(
                ok=True,
                org_id=self.org_id,
                credential_kind=self.credential_kind,
                cluster_name=cluster_name,
                granted_privileges=dict(self._granted_privileges),
            )
        except Exception as exc:
            return ElasticsearchCloudHealth(
                ok=False,
                org_id=self.org_id,
                credential_kind=self.credential_kind,
                granted_privileges=dict(self._granted_privileges),
                error=_scrub(str(exc), raw_secret),
            )
