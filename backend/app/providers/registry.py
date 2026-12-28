import os

from .base import ProviderAdapter, UnconfiguredProvider
from .weather import WeatherProvider
from .radar import MultiRadarProvider, RadarProvider
from .iem_radar import IEMRadarProvider, DEFAULT_BOUNDS
from .satellite import SatelliteProvider
from .lightning import LightningProvider
from .nwp import NWPProvider
from .open_meteo import OpenMeteoWeatherProvider, OpenMeteoGFSProvider
from .met_forecast import ResilientWeatherProvider

SOURCE_TYPES = ("weather", "radar", "satellite", "lightning", "nwp")
ADAPTERS = {
    "weather": WeatherProvider,
    "radar": RadarProvider,
    "satellite": SatelliteProvider,
    "lightning": LightningProvider,
    "nwp": NWPProvider,
}


class ProviderRegistry:
    def __init__(self, providers: dict[str, ProviderAdapter] | None = None):
        self.providers = providers or {source: provider_from_environment(source) for source in SOURCE_TYPES}

    def get(self, source_type: str) -> ProviderAdapter:
        return self.providers[source_type]

    def all(self) -> dict[str, ProviderAdapter]:
        return self.providers

    def configured_source_types(self) -> list[str]:
        return [
            source_type
            for source_type, provider in self.providers.items()
            if provider.metadata.provider_name != "not_configured" and getattr(provider, "is_configured", True)
        ]


def provider_from_environment(source_type: str) -> ProviderAdapter:
    prefix = source_type.upper()
    latitude = _optional_float(os.getenv("OPEN_METEO_LATITUDE", ""), "OPEN_METEO_LATITUDE")
    longitude = _optional_float(os.getenv("OPEN_METEO_LONGITUDE", ""), "OPEN_METEO_LONGITUDE")
    if (latitude is None) != (longitude is None):
        raise ValueError("OPEN_METEO_LATITUDE and OPEN_METEO_LONGITUDE must be configured together.")
    if source_type == "weather" and os.getenv("WEATHER_PROVIDER", "").strip().casefold() == "open_meteo":
        return ResilientWeatherProvider(latitude, longitude)
    if source_type == "nwp" and os.getenv("NWP_PROVIDER", "").strip().casefold() == "noaa_gfs_via_open_meteo":
        return OpenMeteoGFSProvider(latitude, longitude)
    if source_type == "radar" and os.getenv("RADAR_PROVIDER", "").strip().casefold() == "iem_nexrad_research":
        bounds = os.getenv("IEM_RADAR_BOUNDS", "").strip()
        return IEMRadarProvider(tuple(map(float, bounds.split(","))) if bounds else DEFAULT_BOUNDS)
    url = os.getenv(f"{prefix}_API_URL", "").strip()
    radar_urls = [item.strip() for item in os.getenv("RADAR_API_URLS", "").split(";") if item.strip()] if source_type == "radar" else []
    if not url and not radar_urls:
        return UnconfiguredProvider(source_type)
    provider_name = os.getenv(f"{prefix}_PROVIDER", "custom_http_json").strip() or "custom_http_json"
    coverage_text = os.getenv(f"{prefix}_COVERAGE_BOUNDS", "").strip()
    coverage = None
    if coverage_text:
        bounds = [float(value.strip()) for value in coverage_text.split(",")]
        if len(bounds) != 4:
            raise ValueError(f"{prefix}_COVERAGE_BOUNDS must contain south,north,west,east.")
        coverage = {
            "south": bounds[0],
            "north": bounds[1],
            "west": bounds[2],
            "east": bounds[3],
            "description": os.getenv(f"{prefix}_COVERAGE_DESCRIPTION") or None,
        }
    if source_type == "radar" and radar_urls:
        return MultiRadarProvider([
            RadarProvider(source_type="radar", provider_name=f"{provider_name}_{index + 1}", data_source=endpoint,
                          url=endpoint, api_key=os.getenv(f"RADAR_API_KEY", ""), geographic_coverage=coverage)
            for index, endpoint in enumerate(radar_urls)
        ])
    return ADAPTERS[source_type](
        source_type=source_type,
        provider_name=provider_name,
        data_source=url,
        url=url,
        api_key=os.getenv(f"{prefix}_API_KEY", ""),
        geographic_coverage=coverage,
    )


def _optional_float(value: str, name: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number.") from exc
    bound = 90 if name.endswith("LATITUDE") else 180
    if not -bound <= parsed <= bound:
        raise ValueError(f"{name} is outside WGS84 bounds.")
    return parsed
