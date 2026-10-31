from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.observations import DataSourceStatus, GeographicCoverage


class FusedAtmosphereCell(BaseModel):
    latitude: float = Field(ge=-90, le=90, description="Cell center latitude, WGS84")
    longitude: float = Field(ge=-180, le=180, description="Cell center longitude, WGS84")
    window_start: AwareDatetime
    window_end: AwareDatetime
    quality_status: Literal["complete", "partial"]
    observation_count: int = Field(ge=1)
    available_source_types: list[str]
    missing_source_types: list[str]
    providers_by_source_type: dict[str, list[str]]
    numeric_features: dict[str, list[float]]
    units_by_feature: dict[str, str]
    observation_timestamps: list[AwareDatetime]


class FusionQualityReport(BaseModel):
    input_counts: dict[str, int]
    output_cells: int = Field(ge=0)
    complete_cells: int = Field(ge=0)
    partial_cells: int = Field(ge=0)
    missing_source_types: list[str]
    warnings: list[str] = Field(default_factory=list)
    interpolation_applied: Literal[False] = False
    reprojection_applied: Literal[False] = False


class FusionResponse(BaseModel):
    mode: Literal["live", "unavailable"]
    is_demo: Literal[False] = False
    message: str
    temporal_window_minutes: int = Field(ge=1)
    grid_size_degrees: float = Field(gt=0)
    sources: list[DataSourceStatus]
    coverage_by_source: dict[str, GeographicCoverage | None]
    quality: FusionQualityReport
    cells: list[FusedAtmosphereCell]
