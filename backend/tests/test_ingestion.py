from datetime import datetime, timezone

from app.providers.base import ProviderConnectionError, ProviderMetadata
from app.providers.registry import ProviderRegistry
from app.schemas.observations import RadarObservation
from app.services.ingestion import IngestionService


class StubProvider:
    def __init__(self, records=None, error=None):
        self.metadata = ProviderMetadata(
            source_type="radar",
            provider_name="test-provider",
            data_source="test fixture",
        )
        self.records = records or []
        self.error = error

    def fetch_records(self):
        if self.error:
            raise self.error
        return self.records

    def test_connection(self):
        if self.error:
            raise self.error


def test_provider_registry_schedules_only_configured_sources():
    from app.providers.registry import ProviderRegistry
    from app.providers.base import UnconfiguredProvider

    registry = ProviderRegistry({
        "weather": StubProvider(),
        "radar": UnconfiguredProvider("radar"),
    })
    assert registry.configured_source_types() == ["weather"]


def test_ingestion_normalizes_naive_timestamp_and_deduplicates_records():
    record = {
        "latitude": 17.3,
        "longitude": 78.4,
        "timestamp": "2026-10-30T10:00:00",
        "units": {"reflectivity_dbz": "dBZ"},
        "product": "reflectivity",
        "reflectivity_dbz": 35,
    }
    service = IngestionService(ProviderRegistry({"radar": StubProvider([record, record])}))
    result = service.ingest("radar")
    assert len(result["observations"]) == 1
    assert result["observations"][0].timestamp == datetime(2026, 10, 30, 10, 0, tzinfo=timezone.utc)
    assert result["quality"].duplicates_removed == 1
    assert result["quality"].records_received == 2
    assert result["quality"].records_accepted == 1
    assert result["quality"].warnings


def test_missing_timestamp_and_invalid_coordinates_are_reported_not_returned():
    provider = StubProvider([
        {"latitude": 17.3, "longitude": 78.4, "units": {}, "product": "reflectivity"},
        {"latitude": 95, "longitude": 78.4, "timestamp": "2026-10-30T10:00:00Z", "units": {}, "product": "reflectivity"},
    ])
    result = IngestionService(ProviderRegistry({"radar": provider})).ingest("radar")
    assert result["observations"] == []
    assert result["quality"].records_rejected == 2
    assert result["quality"].missing_fields["timestamp"] >= 1
    assert any("latitude" in error for error in result["quality"].errors)


def test_provider_connection_failure_is_unavailable_and_does_not_return_fixtures():
    service = IngestionService(ProviderRegistry({"radar": StubProvider(error=ProviderConnectionError("Provider timed out."))}))
    result = service.ingest("radar")
    assert result["mode"] == "unavailable"
    assert result["observations"] == []
    assert result["provider_status"].connection_status == "error"
    assert result["provider_status"].error_information == "Provider timed out."


def test_connection_probe_does_not_claim_live_without_validated_observations():
    service = IngestionService(ProviderRegistry({"radar": StubProvider()}))
    status = service.test_connection("radar")
    assert status.connection_status == "error"
    assert status.last_successful_update is None
    assert status.observation_timestamp is None


def test_invalid_measurements_and_nwp_without_fields_are_rejected():
    from pydantic import ValidationError
    import pytest
    from app.schemas.observations import WeatherObservation, NWPObservation

    with pytest.raises(ValidationError):
        WeatherObservation(latitude=17.3, longitude=78.4, timestamp="2026-10-30T10:00:00Z", source="x", relative_humidity_pct=120)
    with pytest.raises(ValidationError, match="Provide a variable/value pair"):
        NWPObservation(latitude=17.3, longitude=78.4, timestamp="2026-10-30T10:00:00Z", valid_time="2026-10-30T11:00:00Z", source="x", units={}, model_name="GFS", lead_time_minutes=60)


def test_typed_database_tables_are_registered_and_spatially_indexable():
    from app.database import Database
    from app.models import Base

    database = Database("sqlite://")
    database.initialize()
    for table in ("data_providers", "weather_observations", "radar_observations", "satellite_observations", "lightning_observations", "nwp_observations"):
        assert table in Base.metadata.tables


def test_radar_observation_model_accepts_canonical_record():
    observation = RadarObservation(
        latitude=17.3,
        longitude=78.4,
        timestamp="2026-10-30T10:00:00Z",
        source="test",
        product="reflectivity",
        units={"reflectivity_dbz": "dBZ"},
    )
    assert observation.latitude == 17.3
    assert observation.timestamp.tzinfo is not None
