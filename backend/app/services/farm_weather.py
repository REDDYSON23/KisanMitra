"""Forecast-based planning, not an official warning or trained nowcast."""
from datetime import datetime, timezone, timedelta
from math import isfinite
from app.providers.met_forecast import ResilientWeatherProvider
from app.schemas.observations import WeatherObservation

def forecast(latitude, longitude, now=None, provider=None):
    now = now or datetime.now(timezone.utc)
    provider = provider or ResilientWeatherProvider(latitude, longitude)
    raw = provider.fetch_records()
    rows = {}
    for item in raw:
        r = WeatherObservation.model_validate(item)
        t = r.forecast_valid_time
        if r.data_kind == "forecast" and t and now <= t <= now + timedelta(hours=24) and t.minute == 0 and t.second == 0:
            if any(getattr(r, k) is not None for k in ("temperature_c", "precipitation_mm", "wind_speed_m_s")):
                rows[t] = r.model_dump(mode="json")
    return [rows[t] for t in sorted(rows)]

def planning(rows, crop):
    rain = [r["precipitation_mm"] for r in rows if r.get("precipitation_mm") is not None]
    wind = [r["wind_speed_m_s"] for r in rows if r.get("wind_speed_m_s") is not None]
    result = {"crop": crop, "rain_mm": round(sum(rain), 2) if rain else None,
              "max_wind_kmh": round(max(wind)*3.6, 1) if wind else None, "forecast_hours":len(rows), "rain_hours":len(rain), "flags": [], "items": []}
    if not rows:
        result["items"].append("No forecast available. Check local official weather information before field work.")
        return result
    if rain and sum(rain) >= 10:
        result["flags"].append("rain")
        result["items"].append("Rain is forecast. Check field drainage and soil moisture before deciding on irrigation.")
    elif rain:
        result["items"].append("Check soil moisture and crop stage before irrigation; forecast alone is insufficient.")
    else:
        result["items"].append("Rainfall data is missing; no irrigation estimate is possible.")
    if wind and max(wind)*3.6 >= 30:
        result["flags"].append("wind")
        result["items"].append("Elevated wind is forecast. Review field operations and equipment security.")
    crop_notes = {"paddy": "Inspect bunds and drainage outlets.", "cotton": "Inspect waterlogging and field access.",
                  "maize": "Inspect drainage and plant lodging.", "chilli": "Check drainage and crop condition."}
    result["items"].append(crop_notes.get(crop, "Inspect field conditions."))
    return result
