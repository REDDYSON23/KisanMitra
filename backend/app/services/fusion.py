"""Deterministic point-observation alignment without unsupported interpolation."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from math import floor
from pydantic import BaseModel

from app.schemas.fusion import FusedAtmosphereCell, FusionQualityReport
from app.services.ingestion import OBSERVATION_MODELS

METADATA_FIELDS = {"latitude", "longitude", "timestamp", "valid_time", "source", "units", "model_name", "satellite", "channel", "station_id", "product", "event_type", "polarity", "measurement_kind", "variable", "lead_time_minutes"}


def _window_start(timestamp: datetime, size_minutes: int) -> datetime:
    seconds = int(timestamp.astimezone(timezone.utc).timestamp())
    length = size_minutes * 60
    return datetime.fromtimestamp(seconds - seconds % length, tz=timezone.utc)


def _grid_index(value: float, minimum: float, maximum: float, step: float) -> int:
    index = floor((value - minimum) / step)
    last = max(0, floor((maximum - minimum) / step))
    return min(index, last)


def fuse_observation_sets(
    observations_by_source: dict[str, list[BaseModel]],
    window_minutes: int = 10,
    grid_size_degrees: float = 0.25,
) -> tuple[list[FusedAtmosphereCell], FusionQualityReport]:
    if not 1 <= window_minutes <= 360:
        raise ValueError("window_minutes must be between 1 and 360.")
    if not 0.01 <= grid_size_degrees <= 10:
        raise ValueError("grid_size_degrees must be between 0.01 and 10 degrees.")

    source_types = tuple(OBSERVATION_MODELS)
    input_counts = {source: len(observations_by_source.get(source, [])) for source in source_types}
    grouped: dict[tuple[datetime, int, int], list[tuple[str, BaseModel]]] = defaultdict(list)
    for source_type, records in observations_by_source.items():
        if source_type not in OBSERVATION_MODELS:
            continue
        for observation in records:
            start = _window_start(observation.timestamp, window_minutes)
            lat_index = _grid_index(observation.latitude, -90, 90, grid_size_degrees)
            lon_index = _grid_index(observation.longitude, -180, 180, grid_size_degrees)
            grouped[(start, lat_index, lon_index)].append((source_type, observation))

    all_sources_present = {source for source, count in input_counts.items() if count}
    missing_global = sorted(set(source_types) - all_sources_present)
    cells: list[FusedAtmosphereCell] = []
    for (start, lat_index, lon_index), records in sorted(grouped.items(), key=lambda row: row[0]):
        present = sorted({source for source, _ in records})
        providers: dict[str, set[str]] = defaultdict(set)
        numeric: dict[str, list[float]] = defaultdict(list)
        units: dict[str, str] = {}
        timestamps = []
        for source_type, observation in records:
            providers[source_type].add(observation.source)
            timestamps.append(observation.timestamp)
            payload = observation.model_dump()
            for field_name, value in payload.items():
                if field_name in METADATA_FIELDS or isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                feature_name = f"{source_type}.{field_name}"
                numeric[feature_name].append(float(value))
                unit = observation.units.get(field_name)
                if unit:
                    units[feature_name] = unit
        latitude = min(90.0, -90 + (lat_index + 0.5) * grid_size_degrees)
        longitude = min(180.0, -180 + (lon_index + 0.5) * grid_size_degrees)
        missing = sorted(set(source_types) - set(present))
        cells.append(FusedAtmosphereCell(
            latitude=latitude,
            longitude=longitude,
            window_start=start,
            window_end=start + timedelta(minutes=window_minutes),
            quality_status="complete" if not missing else "partial",
            observation_count=len(records),
            available_source_types=present,
            missing_source_types=missing,
            providers_by_source_type={key: sorted(value) for key, value in providers.items()},
            numeric_features=dict(numeric),
            units_by_feature=units,
            observation_timestamps=sorted(timestamps),
        ))
    complete = sum(cell.quality_status == "complete" for cell in cells)
    partial = len(cells) - complete
    warnings = []
    if missing_global:
        warnings.append("One or more atmospheric source categories have no observations in this response.")
    if partial:
        warnings.append("Cells have incomplete source coverage; missing values were left missing without interpolation.")
    return cells, FusionQualityReport(
        input_counts=input_counts,
        output_cells=len(cells),
        complete_cells=complete,
        partial_cells=partial,
        missing_source_types=missing_global,
        warnings=warnings,
    )
