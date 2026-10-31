from conftest import api_request
from app.api import routes
from app.providers.base import ProviderMetadata


class FixedWeatherProvider:
    metadata = ProviderMetadata("weather", "unit-test", "unit test fixture")

    def fetch_records(self):
        return [{
            "latitude": 17.385,
            "longitude": 78.486,
            "timestamp": "2026-10-30T10:00:00Z",
            "units": {"temperature_c": "degC"},
            "temperature_c": 29.0,
        }]

    def test_connection(self):
        return None


def test_health_routes_are_available():
    assert api_request("GET", "/api/v1/health").status_code == 200
    assert api_request("GET", "/health").json()["status"] == "ok"


def test_sources_list_and_status_are_explicitly_unconfigured():
    listed = api_request("GET", "/api/v1/sources")
    status = api_request("GET", "/api/v1/sources/status")
    assert listed.status_code == status.status_code == 200
    assert {item["source_type"] for item in listed.json()["sources"]} == {
        "weather", "radar", "satellite", "lightning", "nwp"
    }
    assert status.json()["mode"] == "unavailable"
    assert all(item["connection_status"] == "unavailable" for item in status.json()["sources"])


def test_observation_endpoints_return_empty_unavailable_payloads_without_faking_data():
    for source in ("weather", "radar", "satellite", "lightning", "nwp"):
        response = api_request("GET", f"/api/v1/observations/{source}")
        assert response.status_code == 200
        payload = response.json()
        assert payload["source_type"] == source
        assert payload["data_status"] == "unavailable"
        assert payload["mode"] == "unavailable"
        assert payload["is_demo"] is False
        assert payload["observations"] == []
        assert payload["provider_status"]["connection_status"] == "unavailable"


def test_fusion_api_returns_explicit_unavailable_response_without_sources():
    response = api_request("GET", "/api/v1/fusion?window_minutes=10&grid_size_degrees=0.25")
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "unavailable"
    assert payload["is_demo"] is False
    assert payload["cells"] == []
    assert payload["quality"]["interpolation_applied"] is False
    assert payload["quality"]["missing_source_types"] == ["lightning", "nwp", "radar", "satellite", "weather"]


def test_configured_adapter_observation_updates_source_freshness():
    routes.registry.providers["weather"] = FixedWeatherProvider()
    response = api_request("GET", "/api/v1/observations/weather")
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "live"
    assert payload["is_demo"] is False
    assert payload["observations"][0]["temperature_c"] == 29.0
    assert payload["provider_status"]["last_successful_update"]
    assert payload["provider_status"]["observation_timestamp"] == "2026-10-30T10:00:00Z"
    assert payload["storage_status"] == "available"
    assert payload["quality"]["records_persisted"] == 1
    history = api_request("GET", "/api/v1/observations/history/weather").json()
    assert history["count"] == 1
    assert history["records"][0]["temperature_c"] == 29.0
    duplicate = api_request("GET", "/api/v1/observations/weather").json()
    assert duplicate["quality"]["records_persisted"] == 0
    assert duplicate["quality"]["records_already_stored"] == 1
    refreshed = api_request("GET", "/api/v1/sources/status").json()
    weather = next(item for item in refreshed["sources"] if item["source_type"] == "weather")
    assert weather["connection_status"] == "live"
    assert weather["last_successful_update"]


def test_invalid_coordinates_are_rejected_by_pydantic():
    from pydantic import ValidationError
    import pytest
    from app.schemas.observations import WeatherObservation

    with pytest.raises(ValidationError):
        WeatherObservation(latitude=91, longitude=0, timestamp="2026-10-30T10:00:00Z", source="test")
    with pytest.raises(ValidationError):
        WeatherObservation(latitude=0, longitude=181, timestamp="2026-10-30T10:00:00Z", source="test")


def test_missing_timestamps_are_rejected():
    from pydantic import ValidationError
    import pytest
    from app.schemas.observations import WeatherObservation

    with pytest.raises(ValidationError, match="timestamp"):
        WeatherObservation(latitude=17.3, longitude=78.4, source="test")


def test_observation_bbox_time_and_provider_filters():
    from datetime import datetime, timezone
    import pytest
    from fastapi import HTTPException
    from app.api.routes import observation_filters
    from app.schemas.observations import WeatherObservation, DataQualityReport

    point_inside = WeatherObservation(latitude=17.3, longitude=78.4, timestamp="2026-10-30T10:00:00Z", source="IMD", units={})
    point_outside = WeatherObservation(latitude=25, longitude=78.4, timestamp="2026-10-30T10:00:00Z", source="Other", units={})
    result = {"observations": [point_inside, point_outside], "quality": DataQualityReport(source="x", records_received=2, records_accepted=2, records_rejected=0, duplicates_removed=0)}
    filtered = observation_filters(result, 10, 20, 70, 85, datetime(2026, 10, 30, tzinfo=timezone.utc), None, "imd")
    assert filtered["observations"] == [point_inside]
    assert filtered["quality"].records_returned == 1
    with pytest.raises(HTTPException):
        observation_filters(result, 20, 10, 70, 85, None, None, None)
