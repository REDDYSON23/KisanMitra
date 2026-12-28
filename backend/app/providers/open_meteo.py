"""Open-Meteo public forecast adapter (non-commercial limits apply)."""
import json
import logging
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.providers.base import ProviderAdapter, ProviderConnectionError, ProviderMetadata, ProviderNotConfigured

logger = logging.getLogger(__name__)


class OpenMeteoWeatherProvider(ProviderAdapter):
    """Map Open-Meteo's JSON forecast response to canonical weather records.

    Values are model-derived forecast products, never station observations.
    """
    ENDPOINT = "https://api.open-meteo.com/v1/forecast"
    VARIABLES = (
        "temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,"
        "wind_speed_10m,wind_direction_10m,cloud_cover"
    )

    def __init__(self, latitude: float | None = None, longitude: float | None = None, timeout: int = 12):
        self.latitude, self.longitude = latitude, longitude
        self.timeout = timeout
        self._cache: tuple[float, list[dict]] | None = None
        self.metadata = ProviderMetadata(
            source_type="weather", provider_name="open_meteo_forecast",
            data_source=self.ENDPOINT, data_format="Open-Meteo JSON hourly forecast",
            geographic_coverage={"south": -90, "north": 90, "west": -180, "east": 180, "description": "Global model grid; queried at one configured point"},
            update_interval_seconds=21600, freshness_seconds=14 * 3600,
            data_kind="forecast",
        )

    def fetch_records(self, **query):
        latitude = query.get("latitude", self.latitude)
        longitude = query.get("longitude", self.longitude)
        if latitude is None or longitude is None:
            raise ProviderNotConfigured("Set OPEN_METEO_LATITUDE and OPEN_METEO_LONGITUDE or pass coordinates to the weather API.")
        latitude, longitude = float(latitude), float(longitude)
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ProviderConnectionError("Open-Meteo request coordinates are outside WGS84 bounds.")
        if self._cache and time.monotonic() - self._cache[0] < 300 and (latitude, longitude) == (self.latitude, self.longitude):
            return self._cache[1]
        params = urlencode({"latitude": latitude, "longitude": longitude, "hourly": self.VARIABLES,
                            "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m,cloud_cover",
                            "forecast_days": 2, "timezone": "GMT"})
        payload = self._get_json(f"{self.ENDPOINT}?{params}")
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list) or not hourly["time"]:
            raise ProviderConnectionError("Open-Meteo returned no hourly forecast time series.")
        units = payload.get("hourly_units") or {}
        records = []
        keys = {"temperature_2m": "temperature_c", "relative_humidity_2m": "relative_humidity_pct",
                "precipitation": "precipitation_mm", "wind_speed_10m": "wind_speed_m_s",
                "wind_direction_10m": "wind_direction_deg", "precipitation_probability": "precipitation_probability_pct",
                "cloud_cover": "cloud_cover_pct"}
        for index, stamp in enumerate(hourly["time"]):
            item = {"latitude": payload.get("latitude", latitude), "longitude": payload.get("longitude", longitude),
                    "timestamp": stamp, "forecast_valid_time": stamp, "data_kind": "forecast", "source": "open_meteo_forecast",
                    "units": {"temperature_c": "°C", "relative_humidity_pct": "%", "precipitation_mm": "mm",
                              "wind_speed_m_s": "km/h", "wind_direction_deg": "°"},
                    "forecast_valid_time": stamp}
            for source_key, target_key in keys.items():
                values = hourly.get(source_key)
                if isinstance(values, list) and index < len(values):
                    value = values[index]
                    if value is not None:
                        item[target_key] = float(value)
                        item["units"][target_key] = units.get(source_key, item["units"].get(target_key, "%"))
            # Preserve probability/cloud fields separately without mislabelling them as observations.
            try:
                item["timestamp"] = datetime.fromisoformat(stamp.replace("Z", "+00:00")).replace(tzinfo=timezone.utc).isoformat()
                item["forecast_valid_time"] = item["timestamp"]
            except ValueError as exc:
                raise ProviderConnectionError("Open-Meteo returned an invalid hourly timestamp.") from exc
            item["units"].update({"precipitation_probability_pct": "%", "cloud_cover_pct": "%"})
            if item.get("wind_speed_m_s") is not None:
                item["wind_speed_m_s"] = item["wind_speed_m_s"] / 3.6
                item["units"]["wind_speed_m_s"] = "m/s"
            records.append(item)
        current = payload.get("current")
        if isinstance(current, dict) and current.get("time"):
            current_time = current["time"]
            try:
                current_time = datetime.fromisoformat(current_time.replace("Z", "+00:00")).replace(tzinfo=timezone.utc).isoformat()
            except (TypeError, ValueError) as exc:
                raise ProviderConnectionError("Open-Meteo returned an invalid current timestamp.") from exc
            current_record = {"latitude": payload.get("latitude", latitude), "longitude": payload.get("longitude", longitude),
                              "timestamp": current_time, "forecast_valid_time": current_time, "data_kind": "forecast",
                              "source": "open_meteo_forecast", "units": {},
                              "temperature_c": current.get("temperature_2m"),
                              "relative_humidity_pct": current.get("relative_humidity_2m"),
                              "precipitation_mm": current.get("precipitation"),
                              "wind_direction_deg": current.get("wind_direction_10m"),
                              "cloud_cover_pct": current.get("cloud_cover")}
            if current.get("wind_speed_10m") is not None:
                current_record["wind_speed_m_s"] = float(current["wind_speed_10m"]) / 3.6
            if current_record.get("wind_speed_m_s") is not None:
                current_record["units"]["wind_speed_m_s"] = "m/s"
            for field in ("temperature_c", "relative_humidity_pct", "precipitation_mm", "wind_direction_deg", "cloud_cover_pct"):
                if current_record.get(field) is not None:
                    current_record["units"][field] = {"temperature_c": "°C", "relative_humidity_pct": "%", "precipitation_mm": "mm", "wind_direction_deg": "°", "cloud_cover_pct": "%"}[field]
            records.insert(0, current_record)
        if not records:
            raise ProviderConnectionError("Open-Meteo response contained no usable hourly records.")
        if (latitude, longitude) == (self.latitude, self.longitude):
            self._cache = (time.monotonic(), records)
        return records

    @property
    def is_configured(self):
        return self.latitude is not None and self.longitude is not None

    def test_connection(self):
        if self.latitude is None or self.longitude is None:
            raise ProviderNotConfigured("Set OPEN_METEO_LATITUDE and OPEN_METEO_LONGITUDE to enable scheduled ingestion.")
        records = self.fetch_records()
        if not records or not all("timestamp" in record and "forecast_valid_time" in record for record in records):
            raise ProviderConnectionError("Open-Meteo response failed timestamp validation.")

    def _get_json(self, url):
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "KisanMitra-AI/0.1"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read(10 * 1024 * 1024 + 1)
            if len(body) > 10 * 1024 * 1024:
                raise ProviderConnectionError("Open-Meteo response exceeded 10 MB.")
            payload = json.loads(body)
        except HTTPError as exc:
            logger.warning("Open-Meteo returned HTTP %s", exc.code)
            raise ProviderConnectionError(f"Open-Meteo returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            logger.warning("Open-Meteo connection failed: %s", type(exc).__name__)
            raise ProviderConnectionError("Open-Meteo could not be reached or timed out.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderConnectionError("Open-Meteo response was not valid JSON.") from exc
        if not isinstance(payload, dict) or payload.get("error"):
            raise ProviderConnectionError("Open-Meteo returned an API error response.")
        return payload


class OpenMeteoGFSProvider(ProviderAdapter):
    """Public Open-Meteo transport for the global NOAA GFS model fields.

    It is upstream NOAA GFS distributed by Open-Meteo, not a direct NOMADS
    connection. Run metadata is required before any records are accepted. The model update
    metadata describes the provider-reported run, not a per-point run signature.
    """
    ENDPOINT = "https://api.open-meteo.com/v1/gfs"
    META_ENDPOINT = "https://api.open-meteo.com/data/ncep_gfs013/static/meta.json"
    VARIABLES = "cape,convective_inhibition,temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m"

    def __init__(self, latitude=None, longitude=None, timeout=12):
        self.latitude, self.longitude, self.timeout = latitude, longitude, timeout
        self._cache = None
        self.metadata = ProviderMetadata(
            source_type="nwp", provider_name="noaa_gfs_via_open_meteo", data_source=self.ENDPOINT,
            data_format="Open-Meteo JSON; NOAA GFS model fields",
            geographic_coverage={"south": -90, "north": 90, "west": -180, "east": 180, "description": "Global model; one configured point"},
            update_interval_seconds=21600, freshness_seconds=14 * 3600,
            data_kind="forecast",
        )

    def fetch_records(self, **query):
        latitude, longitude = query.get("latitude", self.latitude), query.get("longitude", self.longitude)
        if latitude is None or longitude is None:
            raise ProviderNotConfigured("Set OPEN_METEO_LATITUDE and OPEN_METEO_LONGITUDE or pass coordinates to the NWP API.")
        latitude, longitude = float(latitude), float(longitude)
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ProviderConnectionError("GFS request coordinates are outside WGS84 bounds.")
        if self._cache and time.monotonic() - self._cache[0] < 600 and (latitude, longitude) == (self.latitude, self.longitude):
            return self._cache[1]
        metadata = self._get_json(self.META_ENDPOINT)
        init_epoch = metadata.get("last_run_initialisation_time")
        if not isinstance(init_epoch, (int, float)) or init_epoch <= 0:
            raise ProviderConnectionError("GFS run metadata did not provide a valid initialization time.")
        availability_epoch = metadata.get("last_run_availability_time", init_epoch)
        if not isinstance(availability_epoch, (int, float)) or time.time() - availability_epoch > self.metadata.freshness_seconds:
            raise ProviderConnectionError("GFS model run metadata is stale; no current forecast will be presented as LIVE.")
        init_dt = datetime.fromtimestamp(init_epoch, timezone.utc)
        init_time = init_dt.isoformat()
        params = urlencode({"latitude": latitude, "longitude": longitude, "models": "gfs_global", "hourly": self.VARIABLES,
                            "forecast_days": 2, "timezone": "GMT"})
        payload = self._get_json(f"{self.ENDPOINT}?{params}")
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list) or not hourly["time"]:
            raise ProviderConnectionError("GFS response did not contain hourly forecast data.")
        unit_map = payload.get("hourly_units", {})
        mappings = {"cape": ("cape_j_kg", "J/kg"), "convective_inhibition": ("cin_j_kg", "J/kg"),
                    "relative_humidity_2m": ("relative_humidity_pct", "%"), "precipitation": ("precipitation_mm", "mm"),
                    "wind_speed_10m": ("wind_speed_m_s", "km/h"), "wind_direction_10m": ("wind_direction_deg", "°")}
        records = []
        for index, valid_time in enumerate(hourly["time"]):
            try:
                valid_dt = datetime.fromisoformat(valid_time.replace("Z", "+00:00"))
                if valid_dt.tzinfo is None:
                    valid_dt = valid_dt.replace(tzinfo=timezone.utc)
                valid_dt = valid_dt.astimezone(timezone.utc)
            except (TypeError, ValueError) as exc:
                raise ProviderConnectionError("GFS response contained an invalid forecast valid time.") from exc
            if valid_dt < init_dt:
                continue  # Archived hours precede the advertised current run.
            record = {"latitude": payload.get("latitude", latitude), "longitude": payload.get("longitude", longitude),
                      "timestamp": init_time, "valid_time": valid_dt.isoformat(), "source": "noaa_gfs_via_open_meteo",
                      "model_name": "NOAA GFS global (distributed by Open-Meteo)",
                      "lead_time_minutes": int((valid_dt - init_dt).total_seconds() // 60),
                      "units": {}}
            for key, (field, unit) in mappings.items():
                values = hourly.get(key)
                if isinstance(values, list) and index < len(values) and values[index] is not None:
                    record[field] = float(values[index])
                    record["units"][field] = unit_map.get(key, unit)
            temp_values = hourly.get("temperature_2m")
            if isinstance(temp_values, list) and index < len(temp_values) and temp_values[index] is not None:
                record["variable"], record["value"] = "temperature_2m", float(temp_values[index])
                record["units"]["temperature_2m"] = unit_map.get("temperature_2m", "°C")
            if len(record["units"]) > 0:
                records.append(record)
        if not records:
            raise ProviderConnectionError("GFS response contained no valid model values.")
        if (latitude, longitude) == (self.latitude, self.longitude):
            self._cache = (time.monotonic(), records)
        return records

    @property
    def is_configured(self):
        return self.latitude is not None and self.longitude is not None

    def test_connection(self):
        records = self.fetch_records()
        if not records or not all("timestamp" in item and "valid_time" in item for item in records):
            raise ProviderConnectionError("GFS retrieval did not pass run and valid-time checks.")

    def _get_json(self, url):
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "KisanMitra-AI/0.1"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read(10 * 1024 * 1024 + 1)
            if len(body) > 10 * 1024 * 1024:
                raise ProviderConnectionError("GFS response exceeded 10 MB.")
            payload = json.loads(body)
        except HTTPError as exc:
            logger.warning("Open-Meteo GFS returned HTTP %s", exc.code)
            raise ProviderConnectionError(f"Open-Meteo GFS returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            logger.warning("Open-Meteo GFS connection failed: %s", type(exc).__name__)
            raise ProviderConnectionError("Open-Meteo GFS could not be reached or timed out.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderConnectionError("Open-Meteo GFS response was not valid JSON.") from exc
        if not isinstance(payload, dict) or payload.get("error"):
            raise ProviderConnectionError("Open-Meteo GFS returned an API error response.")
        return payload
