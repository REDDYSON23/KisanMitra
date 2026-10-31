import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import Database
from app.models import (LightningObservationRecord, NWPObservationRecord, ObservationRecord,
                        ProviderRecord, ProviderStatusRecord, RadarObservationRecord,
                        SatelliteObservationRecord, WeatherObservationRecord)

logger = logging.getLogger(__name__)
TYPED_MODELS = {
    "weather": WeatherObservationRecord,
    "radar": RadarObservationRecord,
    "satellite": SatelliteObservationRecord,
    "lightning": LightningObservationRecord,
    "nwp": NWPObservationRecord,
}


class ObservationRepository:
    def __init__(self, database: Database | None = None):
        self.database = database or Database()

    def initialize(self) -> None:
        self.database.initialize()

    def persist_batch(self, source_type: str, result: dict[str, Any]) -> dict[str, int]:
        if not self.database.initialized:
            self.initialize()
        inserted = 0
        already_stored = 0
        ingested_at = datetime.now(timezone.utc)
        with self.database.sessions.begin() as session:
            for observation in result["observations"]:
                payload = observation.model_dump(mode="json")
                fingerprint = hashlib.sha256(
                    json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                record = ObservationRecord(
                    source_type=source_type,
                    source=observation.source,
                    observation_timestamp=observation.timestamp,
                    latitude=observation.latitude,
                    longitude=observation.longitude,
                    units=observation.units,
                    payload=payload,
                    fingerprint=fingerprint,
                    ingested_at=ingested_at,
                )
                typed_record = TYPED_MODELS[source_type](
                    source=observation.source,
                    observation_timestamp=observation.timestamp,
                    latitude=observation.latitude,
                    longitude=observation.longitude,
                    location=f"POINT({observation.longitude} {observation.latitude})",
                    units=observation.units,
                    payload=payload,
                    fingerprint=fingerprint,
                    ingested_at=ingested_at,
                )
                try:
                    with session.begin_nested():
                        session.add(record)
                        session.add(typed_record)
                        session.flush()
                    inserted += 1
                except IntegrityError:
                    already_stored += 1

            status = result["provider_status"].model_dump(mode="json")
            row = session.get(ProviderStatusRecord, source_type)
            if row is None:
                session.add(ProviderStatusRecord(source_type=source_type, status=status, updated_at=ingested_at))
            else:
                row.status = status
                row.updated_at = ingested_at
            configured_provider = ProviderRecord(
                source_type=source_type,
                provider_name=status["provider_name"],
                data_source=status["data_source"],
                configuration={"format": status["data_format"], "coverage": status.get("geographic_coverage")},
                status=status,
                updated_at=ingested_at,
            )
            existing_provider = session.get(ProviderRecord, source_type)
            if existing_provider is None:
                session.add(configured_provider)
            else:
                existing_provider.provider_name = configured_provider.provider_name
                existing_provider.data_source = configured_provider.data_source
                existing_provider.configuration = configured_provider.configuration
                existing_provider.status = status
                existing_provider.updated_at = ingested_at

        quality = result.get("quality")
        if quality is not None:
            quality.records_persisted = inserted
            quality.records_already_stored = already_stored
        return {"records_persisted": inserted, "records_already_stored": already_stored}

    def get_history(self, source_type: str, limit: int = 100) -> list[dict[str, Any]]:
        with self.database.sessions() as session:
            rows = session.scalars(
                select(ObservationRecord)
                .where(ObservationRecord.source_type == source_type)
                .order_by(ObservationRecord.observation_timestamp.desc(), ObservationRecord.id.desc())
                .limit(limit)
            ).all()
            return [row.payload for row in rows]

    def get_source_status(self, source_type: str) -> dict[str, Any] | None:
        with self.database.sessions() as session:
            row = session.get(ProviderStatusRecord, source_type)
            return row.status if row else None

    def get_all_source_statuses(self) -> dict[str, dict[str, Any]]:
        with self.database.sessions() as session:
            rows = session.scalars(select(ProviderStatusRecord)).all()
            return {row.source_type: row.status for row in rows}

    def health(self) -> tuple[bool, str | None]:
        return self.database.check()
