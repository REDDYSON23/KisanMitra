from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


class ProviderNotConfigured(Exception):
    """Raised when no endpoint has been configured for a source."""


class ProviderConnectionError(Exception):
    """Raised for remote failures without exposing credentials or URLs."""


@dataclass(frozen=True)
class ProviderMetadata:
    source_type: str
    provider_name: str
    data_source: str
    data_format: str = "JSON (canonical schema)"
    geographic_coverage: dict[str, Any] | None = None
    update_interval_seconds: int | None = None
    freshness_seconds: int | None = None
    data_kind: str = "observation"


class ProviderAdapter(ABC):
    metadata: ProviderMetadata

    @abstractmethod
    def fetch_records(self, **query: Any) -> list[dict[str, Any]]:
        """Fetch source records and return canonical observation dictionaries."""

    @abstractmethod
    def test_connection(self) -> None:
        """Raise a provider error unless the configured source responds successfully."""

    def retry_delay_seconds(self, attempt: int) -> int:
        """Exponential retry backoff, capped at five minutes."""
        return min(300, 5 * (2 ** max(0, min(attempt, 6))))


class UnconfiguredProvider(ProviderAdapter):
    def __init__(self, source_type: str):
        self.metadata = ProviderMetadata(
            source_type=source_type,
            provider_name="not_configured",
            data_source="No provider configured",
            data_format="JSON (canonical schema expected)",
        )

    def fetch_records(self, **query: Any) -> list[dict[str, Any]]:
        raise ProviderNotConfigured(f"No {self.metadata.source_type} provider is configured.")

    def test_connection(self) -> None:
        raise ProviderNotConfigured(f"No {self.metadata.source_type} provider is configured.")
