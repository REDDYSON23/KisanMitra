from datetime import datetime, timezone

import pytest

from app.providers.open_meteo import OpenMeteoGFSProvider, OpenMeteoWeatherProvider
from app.schemas.observations import NWPObservation, WeatherObservation


def test_open_meteo_weather_maps_hourly_forecast_and_current_values():
    provider = OpenMeteoWeatherProvider(17.385, 78.486)
    provider._get_json = lambda _url: {
        "latitude": 17.4, "longitude": 78.5,
        "current": {"time": "2026-10-30T10:00", "temperature_2m": 30, "relative_humidity_2m": 55,
                    "precipitation": 0, "wind_speed_10m": 18, "wind_direction_10m": 120, "cloud_cover": 40},
        "hourly_units": {"temperature_2m": "°C", "wind_speed_10m": "km/h"},
        "hourly": {"time": ["2026-10-30T10:00", "2026-10-30T11:00"], "temperature_2m": [30, 31],
                   "relative_humidity_2m": [55, 50], "precipitation": [0, 1],
                   "precipitation_probability": [10, 30], "wind_speed_10m": [18, 21],
                   "wind_direction_10m": [120, 130], "cloud_cover": [40, 65]},
    }
    records = provider.fetch_records()
    assert len(records) == 3
    first = WeatherObservation.model_validate(records[0])
    assert first.data_kind == "forecast"
    assert first.temperature_c == 30
    assert records[0]["wind_speed_m_s"] == pytest.approx(5)
    assert records[1]["precipitation_probability_pct"] == 10
    assert records[1]["forecast_valid_time"].endswith("+00:00")


def test_open_meteo_weather_refuses_missing_coordinates_and_rejects_bad_coordinate():
    provider = OpenMeteoWeatherProvider()
    with pytest.raises(Exception, match="Set OPEN_METEO_LATITUDE"):
        provider.fetch_records()
    with pytest.raises(Exception, match="outside WGS84"):
        provider.fetch_records(latitude=91, longitude=0)


def test_gfs_requires_run_metadata_and_builds_init_and_valid_times():
    provider = OpenMeteoGFSProvider(17.385, 78.486)
    init = datetime(2026, 10, 30, 6, tzinfo=timezone.utc).timestamp()
    def fake_json(url):
        if url == provider.META_ENDPOINT:
            return {"last_run_initialisation_time": init, "last_run_availability_time": datetime.now(timezone.utc).timestamp()}
        return {"latitude": 17.4, "longitude": 78.5,
                "hourly_units": {"wind_speed_10m": "km/h"},
                "hourly": {"time": ["2026-10-30T07:00", "2026-10-30T08:00"], "cape": [600, 700],
                           "convective_inhibition": [-20, -10], "relative_humidity_2m": [70, 75],
                           "precipitation": [0.5, 1], "wind_speed_10m": [18, 20],
                           "wind_direction_10m": [100, 110], "temperature_2m": [29, 30]}}
    provider._get_json = fake_json
    records = provider.fetch_records()
    assert len(records) == 2
    valid = NWPObservation.model_validate(records[0])
    assert valid.timestamp == datetime.fromtimestamp(init, timezone.utc)
    assert valid.valid_time == datetime(2026, 10, 30, 7, tzinfo=timezone.utc)
    assert valid.lead_time_minutes == 60
    assert valid.cape_j_kg == 600
    assert valid.cin_j_kg == -20
    assert provider.META_ENDPOINT.endswith("/ncep_gfs013/static/meta.json")


def test_gfs_rejects_missing_model_initialization_metadata():
    provider = OpenMeteoGFSProvider(17.385, 78.486)
    provider._get_json = lambda _url: {}
    with pytest.raises(Exception, match="initialization time"):
        provider.fetch_records()
