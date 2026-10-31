from typing import Any

from app.providers.base import ProviderAdapter, ProviderConnectionError, ProviderMetadata
from app.providers.http_json import HttpJsonProvider


class RadarProvider(HttpJsonProvider):
    """Adapter slot for radar mosaics or individual radar products."""


class MultiRadarProvider(ProviderAdapter):
    """Aggregate canonical observations from independently configured radar APIs."""

    def __init__(self, providers: list[RadarProvider]):
        if not providers:
            raise ValueError("At least one radar endpoint is required.")
        self.providers = providers
        self.last_warnings: list[str] = []
        self.metadata = ProviderMetadata(
            source_type="radar",
            provider_name="multi_radar",
            data_source="; ".join(provider.metadata.data_source for provider in providers),
            data_format="JSON (canonical schema; aggregated radar endpoints)",
            geographic_coverage=None,
        )

    def fetch_records(self, **query) -> list[dict[str, Any]]:
        combined = []
        failures = []
        for provider in self.providers:
            try:
                for record in provider.fetch_records(**query):
                    record.setdefault("source", provider.metadata.provider_name)
                    combined.append(record)
            except ProviderConnectionError as exc:
                failures.append(f"{provider.metadata.provider_name}: {exc}")
        self.last_warnings = ["One or more radar endpoints failed: " + "; ".join(failures)] if failures else []
        if failures and not combined:
            raise ProviderConnectionError("Radar endpoints failed: " + "; ".join(failures))
        return combined

    def test_connection(self) -> None:
        successes = 0
        failures = []
        for provider in self.providers:
            try:
                provider.test_connection()
                successes += 1
            except ProviderConnectionError as exc:
                failures.append(f"{provider.metadata.provider_name}: {exc}")
        if successes == 0:
            raise ProviderConnectionError("No radar endpoints responded successfully: " + "; ".join(failures))

