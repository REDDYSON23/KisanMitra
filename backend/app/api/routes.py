from datetime import datetime, timezone
from typing import Generic, Literal, TypeVar
import logging

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.providers.registry import ProviderRegistry
from app.repositories import ObservationRepository
from app.schemas.observations import (
    DataQualityReport,
    DataSourceStatus,
    LightningObservation,
    NWPObservation,
    RadarObservation,
    SatelliteObservation,
    WeatherObservation,
)
from app.schemas.fusion import FusionResponse
from app.services.ingestion import IngestionService
from app.services.fusion import fuse_observation_sets

router = APIRouter(prefix="/api/v1", tags=["data ingestion"])
registry = ProviderRegistry()
ingestion = IngestionService(registry)
repository = ObservationRepository()
logger = logging.getLogger(__name__)
T = TypeVar("T")


class SourcesResponse(BaseModel):
    sources: list[DataSourceStatus]
    storage_status: Literal["available", "unavailable"]


class SourceStatusResponse(BaseModel):
    mode: Literal["live", "demo", "unavailable"]
    sources: list[DataSourceStatus]
    storage_status: Literal["available", "unavailable"]


class ObservationBatch(BaseModel, Generic[T]):
    source_type: str
    data_status: Literal["observed", "unavailable"]
    mode: Literal["live", "demo", "unavailable"]
    is_demo: bool
    storage_status: Literal["available", "unavailable"]
    provider_status: DataSourceStatus
    quality: DataQualityReport
    observations: list[T]


@router.get("/sources", response_model=SourcesResponse)
def get_sources():
    healthy, _ = repository.health()
    return {"sources": current_source_statuses(), "storage_status": "available" if healthy else "unavailable"}


@router.get("/sources/status", response_model=SourceStatusResponse)
def get_sources_status():
    # Status reads are side-effect free. Only the scheduled ingestor (or an
    # observation request subject to the provider interval cache) contacts vendors.
    sources = current_source_statuses()
    healthy, _ = repository.health()
    return {
        "mode": "live" if any(item.connection_status in {"live", "connected"} for item in sources)
                else "unavailable" if all(item.provider_name == "not_configured" or item.connection_status == "unavailable" for item in sources)
                else "demo",
        "sources": sources,
        "storage_status": "available" if healthy else "unavailable",
    }


def current_source_statuses():
    statuses = ingestion.all_source_statuses()
    try:
        stored = repository.get_all_source_statuses()
    except Exception:
        logger.exception("Could not read persisted provider status; returning process status")
        return statuses
    current = []
    for item in statuses:
        metadata = registry.get(item.source_type).metadata
        provider = registry.get(item.source_type)
        configured = provider.metadata.provider_name != "not_configured" and getattr(provider, "is_configured", True)
        saved = DataSourceStatus.model_validate(stored[item.source_type]) if configured and item.source_type in stored else None
        # Preserve the last successful timestamp over process restarts, but
        # recompute freshness locally and never retain a stale LIVE badge.
        last_success = item.last_successful_update or (saved.last_successful_update if saved else None)
        observation_time = item.observation_timestamp or (saved.observation_timestamp if saved else None)
        is_fresh = None if last_success is None or metadata.freshness_seconds is None else (
            (datetime.now(timezone.utc) - last_success).total_seconds() <= metadata.freshness_seconds
        )
        connection = item.connection_status
        error = item.error_information
        if saved and item.connection_status == "unavailable" and saved.connection_status == "live" and is_fresh:
            connection = "live"
            error = saved.error_information
        if is_fresh is False and connection in {"live", "connected"}:
            connection = "unavailable"
            error = "Provider data is stale; waiting for a successful scheduled retrieval."
        current.append(item.model_copy(update={
            "last_successful_update": last_success,
            "observation_timestamp": observation_time,
            "is_fresh": is_fresh,
            "connection_status": connection,
            "error_information": error,
        }))
    return current


def observation_filters(
    result: dict,
    south: float | None = None, north: float | None = None,
    west: float | None = None, east: float | None = None,
    start: datetime | None = None, end: datetime | None = None,
    provider: str | None = None,
    latitude: float | None = None, longitude: float | None = None,
):
    if (south is None) != (north is None) or (west is None) != (east is None):
        raise HTTPException(status_code=422, detail="Provide both south and north, and both west and east, for bounding-box filtering.")
    if south is not None and not (-90 <= south <= north <= 90):
        raise HTTPException(status_code=422, detail="Latitude bounds must satisfy -90 <= south <= north <= 90.")
    if west is not None and not (-180 <= west <= east <= 180):
        raise HTTPException(status_code=422, detail="Longitude bounds must satisfy -180 <= west <= east <= 180.")
    if start and start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end and end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="start must be earlier than or equal to end.")
    rows = result["observations"]
    result["observations"] = [row for row in rows if
        (south is None or south <= row.latitude <= north) and
        (west is None or west <= row.longitude <= east) and
        (start is None or row.timestamp >= start) and
        (end is None or row.timestamp <= end) and
        (provider is None or row.source.casefold() == provider.casefold())]
    result["quality"].records_returned = len(result["observations"])
    return result


def get_filtered_observations(source_type: str, south, north, west, east, start, end, provider, latitude=None, longitude=None):
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="Provide both latitude and longitude when requesting a point forecast.")
    request_location = {key: value for key, value in {"latitude": latitude, "longitude": longitude}.items() if value is not None}
    return observation_filters(ingest_and_store(source_type, **request_location), south, north, west, east, start, end, provider, latitude, longitude)


FILTERS = {"south": Query(default=None, ge=-90, le=90), "north": Query(default=None, ge=-90, le=90),
           "west": Query(default=None, ge=-180, le=180), "east": Query(default=None, ge=-180, le=180),
           "start": Query(default=None), "end": Query(default=None), "provider": Query(default=None, min_length=1, max_length=200),
           "latitude": Query(default=None, ge=-90, le=90), "longitude": Query(default=None, ge=-180, le=180)}


@router.get("/observations/weather", response_model=ObservationBatch[WeatherObservation])
def get_weather_observations(south: float | None = FILTERS["south"], north: float | None = FILTERS["north"], west: float | None = FILTERS["west"], east: float | None = FILTERS["east"], start: datetime | None = FILTERS["start"], end: datetime | None = FILTERS["end"], provider: str | None = FILTERS["provider"], latitude: float | None = FILTERS["latitude"], longitude: float | None = FILTERS["longitude"]):
    return get_filtered_observations("weather", south, north, west, east, start, end, provider, latitude, longitude)


@router.get("/observations/radar", response_model=ObservationBatch[RadarObservation])
def get_radar_observations(south: float | None = FILTERS["south"], north: float | None = FILTERS["north"], west: float | None = FILTERS["west"], east: float | None = FILTERS["east"], start: datetime | None = FILTERS["start"], end: datetime | None = FILTERS["end"], provider: str | None = FILTERS["provider"], latitude: float | None = FILTERS["latitude"], longitude: float | None = FILTERS["longitude"]):
    return get_filtered_observations("radar", south, north, west, east, start, end, provider, latitude, longitude)


@router.get("/observations/satellite", response_model=ObservationBatch[SatelliteObservation])
def get_satellite_observations(south: float | None = FILTERS["south"], north: float | None = FILTERS["north"], west: float | None = FILTERS["west"], east: float | None = FILTERS["east"], start: datetime | None = FILTERS["start"], end: datetime | None = FILTERS["end"], provider: str | None = FILTERS["provider"], latitude: float | None = FILTERS["latitude"], longitude: float | None = FILTERS["longitude"]):
    return get_filtered_observations("satellite", south, north, west, east, start, end, provider, latitude, longitude)


@router.get("/observations/lightning", response_model=ObservationBatch[LightningObservation])
def get_lightning_observations(south: float | None = FILTERS["south"], north: float | None = FILTERS["north"], west: float | None = FILTERS["west"], east: float | None = FILTERS["east"], start: datetime | None = FILTERS["start"], end: datetime | None = FILTERS["end"], provider: str | None = FILTERS["provider"], latitude: float | None = FILTERS["latitude"], longitude: float | None = FILTERS["longitude"]):
    return get_filtered_observations("lightning", south, north, west, east, start, end, provider, latitude, longitude)


@router.get("/observations/nwp", response_model=ObservationBatch[NWPObservation])
def get_nwp_observations(south: float | None = FILTERS["south"], north: float | None = FILTERS["north"], west: float | None = FILTERS["west"], east: float | None = FILTERS["east"], start: datetime | None = FILTERS["start"], end: datetime | None = FILTERS["end"], provider: str | None = FILTERS["provider"], latitude: float | None = FILTERS["latitude"], longitude: float | None = FILTERS["longitude"]):
    return get_filtered_observations("nwp", south, north, west, east, start, end, provider, latitude, longitude)


@router.get("/fusion", response_model=FusionResponse)
def get_fused_observations(
    window_minutes: int = Query(default=10, ge=1, le=360),
    grid_size_degrees: float = Query(default=0.25, ge=0.01, le=10),
):
    observations = {}
    statuses = []
    coverages = {}
    for source_type in ("weather", "radar", "satellite", "lightning", "nwp"):
        result = ingest_and_store(source_type)
        observations[source_type] = result["observations"]
        status = result["provider_status"]
        statuses.append(status)
        coverages[source_type] = status.geographic_coverage
    cells, quality = fuse_observation_sets(observations, window_minutes, grid_size_degrees)
    return {
        "mode": "live" if cells else "unavailable",
        "is_demo": False,
        "message": (
            "Canonical point observations aligned by UTC window and WGS84 grid; no interpolation or reprojection applied."
            if cells else "No provider observations are available for fusion; no demo records were substituted."
        ),
        "temporal_window_minutes": window_minutes,
        "grid_size_degrees": grid_size_degrees,
        "sources": statuses,
        "coverage_by_source": coverages,
        "quality": quality,
        "cells": cells,
    }


def ingest_and_store(source_type: str, **query):
    result = ingestion.ingest(source_type, **query)
    try:
        repository.persist_batch(source_type, result)
        result["storage_status"] = "available"
    except Exception:
        logger.exception("Could not persist %s observations", source_type)
        result["storage_status"] = "unavailable"
        result["quality"].errors.append("Persistence failed; this response was not saved to the database.")
    return result


@router.get("/observations/history/{source_type}")
def get_observation_history(source_type: Literal["weather", "radar", "satellite", "lightning", "nwp"], limit: int = Query(default=100, ge=1, le=500)):
    try:
        records = repository.get_history(source_type, limit)
    except Exception as exc:
        logger.exception("Could not read %s observation history", source_type)
        raise HTTPException(status_code=503, detail="Observation history is unavailable while persistent storage is offline.") from exc
    return {"source_type": source_type, "count": len(records), "records": records, "storage_status": "available"}

@router.get("/storm-tracks")
def storm_tracks(limit: int = Query(default=5000, ge=100, le=5000)):
    from app.services.storms import associate
    try:
        records = repository.get_history("radar", limit)
        rows = []
        rejected = 0
        for r in records:
            try:
                rows.append(RadarObservation.model_validate(r))
            except ValueError:
                rejected += 1
    except Exception:
        logger.exception("Radar history unavailable")
        return {"mode":"unavailable","tracks":[],"message":"Radar history unavailable."}
    tracks = associate(rows)
    return {"mode":"research" if tracks else "unavailable", "tracks":tracks,
            "input_count":len(rows), "rejected_count":rejected, "history_limit_reached":len(records)==limit,
            "provider_name":registry.get("radar").metadata.provider_name, "coverage":registry.get("radar").metadata.geographic_coverage,
            "message":"Radar reflectivity echo clusters, associated across recent frames. Projection assumes constant motion; no official warning or storm severity is inferred."}
