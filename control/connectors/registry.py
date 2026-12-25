"""Thread-safe registry for Cinipal connector classes and catalog discovery."""

from __future__ import annotations

from control.connectors.base import (
    BaseConnector,
    ConnectorCategory,
    ConnectorConfig,
    ConnectorError,
    ConnectorMetadata,
    HttpTransport,
)


class ConnectorRegistry:
    """Registry mapping vendor slugs to their BaseConnector implementations."""

    def __init__(self) -> None:
        self._classes: dict[str, type[BaseConnector]] = {}

    def register(self, cls: type[BaseConnector]) -> type[BaseConnector]:
        vendor = cls.metadata.vendor
        if not vendor:
            raise ValueError(f"Connector {cls.__name__} has an empty vendor slug.")
        self._classes[vendor] = cls
        return cls

    def get(self, vendor: str) -> type[BaseConnector]:
        try:
            return self._classes[vendor]
        except KeyError as exc:
            raise ConnectorError(f"Unknown connector vendor '{vendor}'.", code="unknown_vendor") from exc

    def create(
        self,
        vendor: str,
        config: ConnectorConfig,
        *,
        transport: HttpTransport | None = None,
    ) -> BaseConnector:
        cls = self.get(vendor)
        return cls(config, transport=transport)

    def vendors(self) -> list[str]:
        return sorted(self._classes.keys())

    def list_metadata(self, *, category: ConnectorCategory | None = None) -> list[ConnectorMetadata]:
        items = [cls.metadata for cls in self._classes.values()]
        if category is not None:
            items = [item for item in items if item.category == category]
        return sorted(items, key=lambda item: (item.category, item.display_name.lower()))

    def __len__(self) -> int:
        return len(self._classes)

    def __contains__(self, vendor: str) -> bool:
        return vendor in self._classes
