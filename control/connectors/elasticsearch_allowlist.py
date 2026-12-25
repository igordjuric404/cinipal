"""Elasticsearch and OpenSearch connector enforcing `indexAllowList` (M09-07, REQ-INT-084).

Supports both `elasticsearch` (official `elasticsearch` client) and `opensearch`
(official `opensearch-py` client) via the `flavor` field. Default-deny: an empty
`indexAllowList` refuses every query, and `*` / `_all` are always refused.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Protocol

SUPPORTED_FLAVORS: frozenset[str] = frozenset({"elasticsearch", "opensearch"})
_FORBIDDEN_PATTERNS: frozenset[str] = frozenset({"*", "_all", "**", "*:*"})


class IndexAllowListError(PermissionError):
    """Raised when an Elasticsearch/OpenSearch query violates `indexAllowList`."""


class SearchClient(Protocol):
    def search(self, *, index: str, body: dict[str, Any]) -> Any: ...


@dataclass(frozen=True)
class ElasticsearchToolSpec:
    name: str
    description: str
    read_only: bool = True


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["url", "secret_ref", "indexAllowList", "environment"],
        "properties": {
            "url": {"type": "string", "minLength": 1},
            "secret_ref": {"type": "string", "minLength": 1},
            "indexAllowList": {"type": "array", "items": {"type": "string"}},
            "environment": {"type": "string", "minLength": 1},
            "flavor": {"type": "string", "enum": sorted(SUPPORTED_FLAVORS), "default": "elasticsearch"},
        },
    }


def _normalize_allowlist(allowlist: Iterable[str] | None) -> list[str]:
    if not allowlist:
        return []
    cleaned = [str(item).strip() for item in allowlist if str(item).strip()]
    return [item for item in cleaned if item.lower() not in _FORBIDDEN_PATTERNS]


def resolve_allowed_indices(
    requested: str | Iterable[str],
    allowlist: Iterable[str] | None,
) -> list[str]:
    """Resolve requested index name(s)/pattern(s) against `indexAllowList` (REQ-INT-084).

    - Empty `indexAllowList`: refuses every query with a message naming `indexAllowList`.
    - `*` or `_all` (or empty): always refused even when `indexAllowList` is populated.
    - Every requested target must match at least one entry in `indexAllowList`; only
      matched index names/patterns are returned.
    """
    allowed = _normalize_allowlist(allowlist)
    if not allowed:
        raise IndexAllowListError(
            "query refused: indexAllowList is empty or missing; configure allowed indices first (REQ-INT-084)"
        )

    if isinstance(requested, str):
        tokens = [t.strip() for t in requested.split(",") if t.strip()]
    else:
        tokens = [str(t).strip() for t in requested if str(t).strip()]

    if not tokens:
        raise IndexAllowListError("query refused: index pattern is empty (REQ-INT-084)")

    matched: list[str] = []
    for tok in tokens:
        if tok.lower() in _FORBIDDEN_PATTERNS:
            raise IndexAllowListError(
                f"query refused: wildcard/all target {tok!r} is forbidden even when indexAllowList is set (REQ-INT-084)"
            )
        # Exact or glob match: either `tok` is matched by an allowlist glob (e.g. allowlist `logs-prod-*`
        # matches `logs-prod-2026`), or `tok` is a glob that selects specific concrete allowlist entries.
        if any(fnmatch.fnmatchcase(tok, pattern) for pattern in allowed):
            if tok not in matched:
                matched.append(tok)
            continue
        glob_hits = [entry for entry in allowed if fnmatch.fnmatchcase(entry, tok)]
        if glob_hits:
            for hit in glob_hits:
                if hit not in matched:
                    matched.append(hit)
            continue
        raise IndexAllowListError(
            f"query refused: index {tok!r} is not matched by indexAllowList (REQ-INT-084)"
        )

    if not matched:
        raise IndexAllowListError("query refused: no index matched indexAllowList (REQ-INT-084)")
    return matched


class ElasticsearchAllowlistConnector:
    """Read-only Elasticsearch / OpenSearch connector enforcing `indexAllowList`."""

    plugin_type = "elasticsearch"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        token_provider: Callable[[str], str] | None = None,
        client: SearchClient | None = None,
    ) -> None:
        flavor = str(config.get("flavor") or "elasticsearch").strip().lower()
        if flavor not in SUPPORTED_FLAVORS:
            raise ValueError(f"unsupported flavor {flavor!r}; expected one of {sorted(SUPPORTED_FLAVORS)}")
        url = str(config.get("url") or "").strip()
        secret_ref = str(config.get("secret_ref") or "").strip()
        environment = str(config.get("environment") or "").strip()
        if not url or not secret_ref or not environment:
            raise ValueError("url, secret_ref, and environment are required")

        self.config = {
            "url": url,
            "secret_ref": secret_ref,
            "indexAllowList": list(config.get("indexAllowList") or []),
            "environment": environment,
            "flavor": flavor,
        }
        self._token_provider = token_provider
        self._client = client

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[ElasticsearchToolSpec]:
        return [
            ElasticsearchToolSpec(
                name="elasticsearch_search",
                description="Search logs/documents across indices allowed by indexAllowList.",
            )
        ]

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _get_client(self) -> SearchClient:
        if self._client is not None:
            return self._client
        api_key = self._token_provider(self.config["secret_ref"]) if self._token_provider else None
        if self.config["flavor"] == "opensearch":
            from opensearchpy import OpenSearch  # type: ignore[import-not-found]

            headers = {"Authorization": f"ApiKey {api_key}"} if api_key else None
            return OpenSearch(hosts=[self.config["url"]], headers=headers)
        from elasticsearch import Elasticsearch  # type: ignore[import-not-found]

        return Elasticsearch(self.config["url"], api_key=api_key)

    def search(self, index: str | Iterable[str], body: dict[str, Any]) -> Any:
        allowed_targets = resolve_allowed_indices(index, self.config["indexAllowList"])
        client = self._get_client()
        return client.search(index=",".join(allowed_targets), body=body)
