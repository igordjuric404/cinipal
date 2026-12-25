"""Outbound gateway primitives."""

from .http import EgressConfig, EgressDeniedError, EgressHTTPClient

__all__ = ["EgressConfig", "EgressDeniedError", "EgressHTTPClient"]
