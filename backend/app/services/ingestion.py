import hashlib
import json
import logging
import copy
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ValidationError

from app.providers.base import ProviderConnectionError, ProviderMetadata, ProviderNotConfigured
from app.providers.registry import ProviderRegistry
from app.schemas.observations import (
    DataQualityReport,
    DataSourceStatus,
    LightningObservation,
    NWPObservation,
    RadarObservation,
    SatelliteObservation,
    WeatherObservation,
)

logger = logging.getLogger(__name__)
OBSERVATION_MODELS: dict[str, type[BaseModel]] = {
    "weather": WeatherObservation,
    "radar": RadarObservation,
    "satellite": SatelliteObservation,
    "lightning": LightningObservation,
    "nwp": NWPObservation,
}


class IngestionService:
    def __init__(self, registry: ProviderRegistry):
        self.registry = registry
        self._last_successful: dict[str, datetime] = {}
        self._last_observation: dict[str, datetime] = {}
        self._connection: dict[str, tuple[str, str | None]] = {}
        self._last_attempt: dict[str, datetime] = {}
        self._cached_results: dict[tuple[str, float | None, float | None], dict[str, Any]] = {}

    def source_status(self, source_type: str) -> DataSourceStatus:
        provider = self.registry.get(source_type)
        metadata: ProviderMetadata = provider.metadata
        connection_status, error = self._connection.get(
            source_type,
            ("unavailable", "Configured provider has not been checked yet.") if metadata.provider_name != "not_configured"
            else ("unavailable", None),
        )
        last_success = self._last_successful.get(source_type)
        fresh_for = metadata.freshness_seconds
        is_fresh = None if last_success is None or fresh_for is None else (datetime.now(timezone.utc) - last_success).total_seconds() <= fresh_for
        if is_fresh is False and connection_status == "live":
            connection_status = "unavailable"
            error = "Provider data is stale; waiting for a successful scheduled retrieval."
        return DataSourceStatus(
            source_type=source_type,
            provider_name=metadata.provider_name,
            data_source=metadata.data_source,
            connection_status=connection_status,
            last_successful_update=last_success,
            observation_timestamp=self._last_observation.get(source_type),
            geographic_coverage=metadata.geographic_coverage,
            data_format=metadata.data_format,
            error_information=error,
            update_interval_seconds=metadata.update_interval_seconds,
            freshness_seconds=fresh_for,
            is_fresh=is_fresh,
            data_kind=metadata.data_kind,
        )

    def all_source_statuses(self) -> list[DataSourceStatus]:
        return [self.source_status(source) for source in OBSERVATION_MODELS]

    def test_connection(self, source_type: str) -> DataSourceStatus:
        provider = self.registry.get(source_type)
        if provider.metadata.provider_name == "not_configured":
            self._connection[source_type] = ("unavailable", None)
            return self.source_status(source_type)
        try:
            records = provider.fetch_records()
            model = OBSERVATION_MODELS[source_type]
            valid = []
            for raw in records:
                item = dict(raw)
                item.setdefault("source", provider.metadata.provider_name)
                item, _ = self._normalize_timestamps(item)
                try:
                    valid.append(model.model_validate(item))
                except ValidationError:
                    continue
            if not valid:
                raise ProviderConnectionError("Provider responded, but returned no records that passed schema validation.")
            now = datetime.now(timezone.utc)
            self._last_successful[source_type] = now
            self._last_observation[source_type] = max(item.timestamp for item in valid)
            self._connection[source_type] = ("live", None)
        except ProviderNotConfigured:
            self._connection[source_type] = ("unavailable", None)
        except ProviderConnectionError as exc:
            self._connection[source_type] = ("error", str(exc))
        except Exception:
            logger.exception("Provider connection test failed for %s", source_type)
            self._connection[source_type] = ("error", "Unexpected connection test error; check backend logs.")
        return self.source_status(source_type)

    def test_all_connections(self) -> list[DataSourceStatus]:
        return [self.test_connection(source) for source in OBSERVATION_MODELS]

    def ingest(self, source_type: str, **query: Any) -> dict[str, Any]:
        provider = self.registry.get(source_type)
        model = OBSERVATION_MODELS[source_type]
        metadata: ProviderMetadata = provider.metadata
        cache_key = (source_type, query.get("latitude"), query.get("longitude"))
        now = datetime.now(timezone.utc)
        minimum_interval = metadata.update_interval_seconds or 30
        last_attempt = self._last_attempt.get(source_type)
        if last_attempt and (now - last_attempt).total_seconds() < minimum_interval:
            if cache_key in self._cached_results:
                cached = copy.deepcopy(self._cached_results[cache_key])
                cached["provider_status"] = self.source_status(source_type)
                cached["quality"].records_persisted = 0
                cached["quality"].records_already_stored = len(cached["observations"])
                cached["quality"].warnings.append("Cached provider response returned to respect the configured update interval.")
                return cached
            return self._unavailable(source_type, metadata, "Provider update interval has not elapsed and this location has no cached response.")
        self._last_attempt[source_type] = now
        records: list[dict[str, Any]] = []
        provider_warnings: list[str] = []
        try:
            records = provider.fetch_records(**query)
            provider_warnings = list(getattr(provider, "last_warnings", []))
            if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
                raise ProviderConnectionError("Provider adapter must return a list of observation objects.")
        except ProviderNotConfigured as exc:
            self._connection[source_type] = ("unavailable", None)
            result = self._unavailable(source_type, metadata, str(exc))
            self._cached_results[cache_key] = result
            return result
        except ProviderConnectionError as exc:
            self._connection[source_type] = ("error", str(exc))
            result = self._unavailable(source_type, metadata, str(exc))
            self._cached_results[cache_key] = result
            return result
        except Exception:
            logger.exception("Unexpected error while fetching %s provider", source_type)
            message = "Unexpected provider error; check backend logs."
            self._connection[source_type] = ("error", message)
            result = self._unavailable(source_type, metadata, message)
            self._cached_results[cache_key] = result
            return result

        accepted: list[BaseModel] = []
        seen: set[str] = set()
        duplicates = 0
        missing_fields: dict[str, int] = {}
        warnings: list[str] = provider_warnings
        errors: list[str] = []

        for index, raw in enumerate(records):
            item = dict(raw)
            item.setdefault("source", metadata.provider_name)
            try:
                item, timestamp_warning = self._normalize_timestamps(item)
            except (ValueError, TypeError):
                errors.append(f"Record {index + 1} rejected: timestamp is invalid.")
                continue
            if timestamp_warning:
                warnings.append(f"Record {index + 1}: timezone-free timestamp interpreted as UTC.")
            for field in model.model_fields:
                if field not in item or item[field] is None:
                    missing_fields[field] = missing_fields.get(field, 0) + 1
            try:
                observation = model.model_validate(item)
            except ValidationError as exc:
                details = "; ".join(
                    f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                    for error in exc.errors()
                )
                errors.append(f"Record {index + 1} rejected: {details}")
                continue
            fingerprint = hashlib.sha256(
                json.dumps(observation.model_dump(mode="json"), sort_keys=True).encode("utf-8")
            ).hexdigest()
            if fingerprint in seen:
                duplicates += 1
                continue
            seen.add(fingerprint)
            accepted.append(observation)

        observation_time = max((item.timestamp for item in accepted), default=None)
        if observation_time:
            self._last_observation[source_type] = observation_time
        if accepted:
            self._last_successful[source_type] = datetime.now(timezone.utc)
            self._connection[source_type] = ("live", None)
        else:
            message = "Provider returned data, but no records passed schema validation."
            self._connection[source_type] = ("error", message)
            errors.append(message)
        quality = DataQualityReport(
            source=metadata.provider_name,
            records_received=len(records),
            records_accepted=len(accepted),
            records_rejected=len(records) - len(accepted) - duplicates,
            duplicates_removed=duplicates,
            missing_fields=missing_fields,
            warnings=warnings,
            errors=errors,
        )
        connected_status = self.source_status(source_type)
        result = {
            "source_type": source_type,
            "data_status": "observed" if accepted else "unavailable",
            "mode": "live" if accepted else "unavailable",
            "is_demo": False,
            "provider_status": connected_status,
            "quality": quality,
            "observations": accepted,
        }
        self._cached_results[cache_key] = result
        return result

    def _unavailable(self, source_type: str, metadata: ProviderMetadata, message: str) -> dict[str, Any]:
        report = DataQualityReport(
            source=metadata.provider_name,
            records_received=0,
            records_accepted=0,
            records_rejected=0,
            duplicates_removed=0,
            warnings=["No observations were returned; no sample records are substituted."],
            errors=[message] if metadata.provider_name != "not_configured" else [],
        )
        return {
            "source_type": source_type,
            "data_status": "unavailable",
            "mode": "unavailable",
            "is_demo": False,
            "provider_status": self.source_status(source_type),
            "quality": report,
            "observations": [],
        }

    @staticmethod
    def _normalize_timestamps(record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        timezone_free = False
        for field in ("timestamp", "valid_time"):
            value = record.get(field)
            if isinstance(value, str):
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            elif isinstance(value, datetime):
                parsed = value
            else:
                continue
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
                timezone_free = True
            record[field] = parsed.astimezone(timezone.utc).isoformat()
        return record, timezone_free
