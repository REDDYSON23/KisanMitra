"""MET Norway global location forecasts, with bounded freshness-aware caching."""
import json
import logging
import time
from collections import OrderedDict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from threading import RLock
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from app.providers.base import ProviderAdapter, ProviderConnectionError, ProviderMetadata, ProviderNotConfigured
from app.providers.open_meteo import OpenMeteoWeatherProvider

URL="https://api.met.no/weatherapi/locationforecast/2.0/compact"
AGENT="KisanMitra/0.4 https://github.com/REDDYSON23/KisanMitra"
logger=logging.getLogger(__name__)
_lock=RLock()
_cache=OrderedDict()
_primary_backoff=0
_met_backoff=0

def mapped(payload,lat,lon):
    result=[]
    for item in payload["properties"]["timeseries"]:
        t=datetime.fromisoformat(item["time"].replace("Z","+00:00"))
        if t.tzinfo is None:raise ValueError("Forecast timestamp missing timezone")
        details=item["data"]["instant"]["details"]
        # MET next_1_hours accumulation belongs to the following hour;
        # align precipitation to the end of that hour, like Open-Meteo.
        result.append({"latitude":lat,"longitude":lon,"timestamp":t.isoformat(),"forecast_valid_time":t.isoformat(),
            "data_kind":"forecast","source":"MET Norway Locationforecast","units":{"temperature_c":"°C",
            "relative_humidity_pct":"%","wind_speed_m_s":"m/s","wind_direction_deg":"°","pressure_hpa":"hPa",
            "cloud_cover_pct":"%","precipitation_mm":"mm"},"temperature_c":details.get("air_temperature"),
            "relative_humidity_pct":details.get("relative_humidity"),"wind_speed_m_s":details.get("wind_speed"),
            "wind_direction_deg":details.get("wind_from_direction"),"pressure_hpa":details.get("air_pressure_at_sea_level"),
            "cloud_cover_pct":details.get("cloud_area_fraction"),"precipitation_mm":None})
    for i,item in enumerate(payload["properties"]["timeseries"][:-1]):
        if i+1>=len(result):break
        a=datetime.fromisoformat(result[i]["timestamp"]);b=datetime.fromisoformat(result[i+1]["timestamp"])
        if (b-a).total_seconds()==3600:
            result[i+1]["precipitation_mm"]=item["data"].get("next_1_hours",{}).get("details",{}).get("precipitation_amount")
    if not result:raise ValueError("No forecast points")
    return result

class ResilientWeatherProvider(ProviderAdapter):
    def __init__(self,latitude=None,longitude=None):
        self.latitude,self.longitude=latitude,longitude
        self.metadata=ProviderMetadata(source_type="weather",provider_name="open_meteo_with_met_norway_fallback",
            data_source="https://api.open-meteo.com/v1/forecast ; "+URL, data_format="Provider JSON forecast",
            geographic_coverage={"south":-90,"north":90,"west":-180,"east":180,"description":"Global model forecasts, source per record"},
            update_interval_seconds=3600,freshness_seconds=21600,data_kind="forecast")
    @property
    def is_configured(self):return self.latitude is not None and self.longitude is not None
    def fetch_records(self,**query):
        global _primary_backoff,_met_backoff
        lat=query.get("latitude",self.latitude);lon=query.get("longitude",self.longitude)
        if lat is None or lon is None:raise ProviderNotConfigured("Select a location first.")
        lat,lon=round(float(lat),3),round(float(lon),3)
        if not (-90<=lat<=90 and -180<=lon<=180):raise ProviderConnectionError("Invalid coordinates.")
        key=(lat,lon)
        with _lock:
            now=time.time()
            if key in _cache and _cache[key][0]>now:
                _cache.move_to_end(key);return self._cached(key,"provider_cache")
            if now>=_primary_backoff:
                try:
                    rows=OpenMeteoWeatherProvider(lat,lon,timeout=6).fetch_records()
                    self._save(key,now+1800,rows);return rows
                except (ProviderConnectionError,ValueError,TypeError,KeyError):
                    _primary_backoff=now+600
                    logger.warning("Primary forecast unavailable; using independently sourced MET Norway fallback.")
            if now<_met_backoff:
                stale=self._stale(key,now)
                if stale:return stale
                raise ProviderConnectionError("Weather providers temporarily unavailable.")
            try:
                req=Request(URL+"?"+urlencode({"lat":lat,"lon":lon}),headers={"User-Agent":AGENT,"Accept":"application/json"})
                with urlopen(req,timeout=10) as response:
                    data=response.read(1_000_001)
                    if len(data)>1_000_000:raise ValueError("Forecast too large")
                    expiry=response.headers.get("Expires")
                rows=mapped(json.loads(data),lat,lon)
                expires=parsedate_to_datetime(expiry).timestamp() if expiry else now+1800
                self._save(key,min(now+3600,max(now+900,expires)),rows);return rows
            except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
                _met_backoff=now+300
                stale=self._stale(key,now)
                if stale:return stale
                raise ProviderConnectionError("Both weather forecast providers unavailable.") from exc
    def _cached(self,key,status):
        return [{**r,"provider_cache_status":status} for r in _cache[key][1]]
    def _stale(self,key,now):
        if key in _cache and now-_cache[key][2]<=7200:
            return self._cached(key,"stale_fallback")
        return None
    def _save(self,key,expiry,rows):
        stamp=time.time()
        for r in rows:r.update(provider_retrieved_at=datetime.fromtimestamp(stamp,timezone.utc).isoformat(),provider_cache_status="available")
        _cache[key]=(expiry,rows,stamp);_cache.move_to_end(key)
        while len(_cache)>128:_cache.popitem(last=False)
    def test_connection(self):self.fetch_records()
