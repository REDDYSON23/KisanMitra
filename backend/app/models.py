from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator, UserDefinedType
from sqlalchemy.sql import func


class PostGISPoint(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw):
        return "geometry(POINT,4326)"

    def bind_expression(self, bindvalue):
        return func.ST_GeomFromText(bindvalue, 4326)

from app.database import Base


class Point4326(TypeDecorator):
    """PostGIS point in production; portable WKT text in SQLite development."""

    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PostGISPoint())
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        return value


class ProviderRecord(Base):
    __tablename__ = "data_providers"

    source_type: Mapped[str] = mapped_column(String(30), primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(200), nullable=False)
    data_source: Mapped[str] = mapped_column(String(500), nullable=False)
    configuration: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ObservationFields:
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    observation_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[str] = mapped_column(Point4326(), nullable=False)
    units: Mapped[dict] = mapped_column(JSON, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def observation_table_args(table_name: str):
    return (
        UniqueConstraint("source", "fingerprint", name=f"uq_{table_name}_source_fingerprint"),
        Index(f"ix_{table_name}_timestamp", "observation_timestamp"),
        Index(f"ix_{table_name}_coordinates", "latitude", "longitude"),
    )


class WeatherObservationRecord(ObservationFields, Base):
    __tablename__ = "weather_observations"
    __table_args__ = observation_table_args(__tablename__)


class RadarObservationRecord(ObservationFields, Base):
    __tablename__ = "radar_observations"
    __table_args__ = observation_table_args(__tablename__)


class SatelliteObservationRecord(ObservationFields, Base):
    __tablename__ = "satellite_observations"
    __table_args__ = observation_table_args(__tablename__)


class LightningObservationRecord(ObservationFields, Base):
    __tablename__ = "lightning_observations"
    __table_args__ = observation_table_args(__tablename__)


class NWPObservationRecord(ObservationFields, Base):
    __tablename__ = "nwp_observations"
    __table_args__ = observation_table_args(__tablename__)


class ObservationRecord(Base):
    """Compatibility/history index retained for existing API consumers."""

    __tablename__ = "observation_records"
    __table_args__ = (
        UniqueConstraint("source_type", "fingerprint", name="uq_observation_source_fingerprint"),
        Index("ix_observation_source_timestamp", "source_type", "observation_timestamp"),
        Index("ix_observation_coordinates", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source: Mapped[str] = mapped_column(String(200), nullable=False)
    observation_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    units: Mapped[dict] = mapped_column(JSON, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProviderStatusRecord(Base):
    __tablename__ = "provider_status_records"

    source_type: Mapped[str] = mapped_column(String(30), primary_key=True)
    status: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
