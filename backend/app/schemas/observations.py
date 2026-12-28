from datetime import datetime, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


class ObservationBase(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timestamp: AwareDatetime
    source: str = Field(min_length=1, max_length=200)
    units: dict[str, str]

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value):
        if isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if isinstance(value, datetime) and value.tzinfo is None:
            # Provider payloads without a timezone are interpreted as UTC by contract.
            value = value.replace(tzinfo=timezone.utc)
        if isinstance(value, datetime):
            return value.astimezone(timezone.utc)
        return value


class WeatherObservation(ObservationBase):
    data_kind: Literal["observation", "forecast"] = "observation"
    forecast_valid_time: AwareDatetime | None = None
    provider_retrieved_at: AwareDatetime | None = None
    provider_cache_status: Literal["available","provider_cache","stale_fallback"] | None = None
    temperature_c: float | None = None
    relative_humidity_pct: float | None = Field(default=None, ge=0, le=100)
    precipitation_mm: float | None = Field(default=None, ge=0)
    wind_speed_m_s: float | None = Field(default=None, ge=0)
    wind_direction_deg: float | None = Field(default=None, ge=0, lt=360)
    pressure_hpa: float | None = Field(default=None, gt=0)
    precipitation_probability_pct: float | None = Field(default=None, ge=0, le=100)
    thunderstorm_probability_pct: float | None = Field(default=None, ge=0, le=100)
    cloud_cover_pct: float | None = Field(default=None, ge=0, le=100)

    @field_validator("forecast_valid_time", mode="before")
    @classmethod
    def normalize_forecast_time(cls, value):
        return ObservationBase.normalize_timestamp(value) if value is not None else value


class RadarObservation(ObservationBase):
    station_id: str | None = None
    product: str
    reflectivity_dbz: float | None = None
    radial_velocity_m_s: float | None = None
    rainfall_rate_mm_h: float | None = Field(default=None, ge=0)
    echo_top_km: float | None = Field(default=None, ge=0)


class SatelliteObservation(ObservationBase):
    satellite: str
    channel: str
    infrared_brightness_temperature_k: float | None = Field(default=None, gt=0)
    cloud_top_temperature_c: float | None = None
    cloud_top_height_km: float | None = Field(default=None, ge=0)
    cloud_growth_rate_c_per_hour: float | None = None
    water_vapour_kg_kg: float | None = Field(default=None, ge=0)


class LightningObservation(ObservationBase):
    measurement_kind: Literal["observed"] = "observed"
    event_type: Literal["cloud_to_ground", "intra_cloud", "total", "unknown"] = "unknown"
    flash_count: int | None = Field(default=None, ge=0)
    flash_rate_hz: float | None = Field(default=None, ge=0)
    peak_current_ka: float | None = None
    polarity: Literal["positive", "negative", "unknown"] = "unknown"


class NWPObservation(ObservationBase):
    model_name: str
    variable: str | None = None
    value: float | None = None
    valid_time: AwareDatetime
    lead_time_minutes: int = Field(ge=0)
    cape_j_kg: float | None = Field(default=None, ge=0)
    cin_j_kg: float | None = None
    wind_speed_m_s: float | None = Field(default=None, ge=0)
    wind_direction_deg: float | None = Field(default=None, ge=0, lt=360)
    relative_humidity_pct: float | None = Field(default=None, ge=0, le=100)
    precipitation_mm: float | None = Field(default=None, ge=0)
    vertical_wind_shear_m_s: float | None = Field(default=None, ge=0)

    @field_validator("valid_time", mode="before")
    @classmethod
    def normalize_valid_time(cls, value):
        return ObservationBase.normalize_timestamp(value)

    @model_validator(mode="after")
    def has_model_variable(self):
        detailed_fields = (self.cape_j_kg, self.cin_j_kg, self.wind_speed_m_s,
                           self.wind_direction_deg, self.relative_humidity_pct,
                           self.precipitation_mm, self.vertical_wind_shear_m_s)
        if self.variable is None and self.value is None and all(item is None for item in detailed_fields):
            raise ValueError("Provide a variable/value pair or at least one supported NWP field.")
        return self


class GeographicCoverage(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    south: float = Field(ge=-90, le=90)
    north: float = Field(ge=-90, le=90)
    west: float = Field(ge=-180, le=180)
    east: float = Field(ge=-180, le=180)
    description: str | None = None

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.south > self.north:
            raise ValueError("coverage south must be less than or equal to north")
        return self


class DataSourceStatus(BaseModel):
    source_type: Literal["weather", "radar", "satellite", "lightning", "nwp"]
    provider_name: str
    data_source: str
    connection_status: Literal["live", "demo", "unavailable", "error", "connected", "not_configured"]
    last_successful_update: AwareDatetime | None = None
    observation_timestamp: AwareDatetime | None = None
    geographic_coverage: GeographicCoverage | None = None
    data_format: str
    error_information: str | None = None
    update_interval_seconds: int | None = None
    freshness_seconds: int | None = None
    is_fresh: bool | None = None
    data_kind: Literal["observation", "forecast", "imagery", "historical", "unknown"] = "unknown"


class DataQualityReport(BaseModel):
    source: str
    records_received: int = Field(ge=0)
    records_accepted: int = Field(ge=0)
    records_rejected: int = Field(ge=0)
    duplicates_removed: int = Field(ge=0)
    records_persisted: int = Field(default=0, ge=0)
    records_already_stored: int = Field(default=0, ge=0)
    records_returned: int = Field(default=0, ge=0)
    missing_fields: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
