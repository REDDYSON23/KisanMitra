from datetime import datetime, timezone

import pytest

from app.schemas.observations import RadarObservation, SatelliteObservation, WeatherObservation
from app.services.fusion import fuse_observation_sets


def radar(source, timestamp, latitude=17.3, longitude=78.4, reflectivity=35):
    return RadarObservation(
        latitude=latitude, longitude=longitude, timestamp=timestamp,
        source=source, units={"reflectivity_dbz": "dBZ"}, product="reflectivity",
        reflectivity_dbz=reflectivity,
    )


def test_two_radar_sources_and_weather_align_to_the_same_grid_window():
    aligned, report = fuse_observation_sets({
        "radar": [
            radar("radar-hyd", "2026-10-30T10:02:00Z"),
            radar("radar-war", "2026-10-30T10:08:00Z", reflectivity=41),
        ],
        "weather": [WeatherObservation(
            latitude=17.31, longitude=78.41, timestamp="2026-10-30T10:04:00Z",
            source="station-1", units={"temperature_c": "degC"}, temperature_c=28,
        )],
    }, window_minutes=10, grid_size_degrees=0.5)

    assert len(aligned) == 1
    cell = aligned[0]
    assert cell.available_source_types == ["radar", "weather"]
    assert cell.providers_by_source_type["radar"] == ["radar-hyd", "radar-war"]
    assert cell.numeric_features["radar.reflectivity_dbz"] == [35.0, 41.0]
    assert cell.numeric_features["weather.temperature_c"] == [28.0]
    assert cell.quality_status == "partial"
    assert report.missing_source_types == ["lightning", "nwp", "satellite"]
    assert report.interpolation_applied is False
    assert report.reprojection_applied is False


def test_timestamp_alignment_uses_utc_windows_and_separates_distant_windows():
    rows, _ = fuse_observation_sets({
        "radar": [
            radar("radar-a", "2026-10-30T10:01:00+00:00"),
            radar("radar-a", "2026-10-30T10:21:00+00:00"),
        ]
    }, window_minutes=10, grid_size_degrees=0.25)
    assert len(rows) == 2
    assert rows[0].window_start.tzinfo == timezone.utc
    assert rows[0].window_start == datetime(2026, 10, 30, 10, 0, tzinfo=timezone.utc)


def test_missing_sources_are_reported_without_filling_or_interpolation():
    rows, report = fuse_observation_sets({"radar": [radar("r1", "2026-10-30T10:02:00Z")]})
    assert rows[0].missing_source_types == ["lightning", "nwp", "satellite", "weather"]
    assert report.partial_cells == 1
    assert report.interpolation_applied is False
    assert any("without interpolation" in warning for warning in report.warnings)


def test_invalid_fusion_configuration_and_observation_types_are_rejected():
    with pytest.raises(ValueError, match="window_minutes"):
        fuse_observation_sets({}, window_minutes=0)
    with pytest.raises(ValueError, match="grid_size_degrees"):
        fuse_observation_sets({}, grid_size_degrees=0)
    with pytest.raises(Exception):
        SatelliteObservation(
            latitude=17, longitude=78, timestamp="not-a-timestamp", source="sat",
            units={}, satellite="INSAT", channel="IR",
        )
