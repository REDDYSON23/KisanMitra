from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from conftest import api_request
from app.services import market_prices as m
from app.providers.met_forecast import mapped,ResilientWeatherProvider
from app.providers.base import ProviderConnectionError

def row(state="Telangana"):
    return {"state":state,"district":"Test district","market":"Test mandi","commodity":"Paddy","variety":"Common","grade":"FAQ",
            "arrival_date":"01/01/2025","min_price":"1000","max_price":"1200","modal_price":"1100"}

def test_market_validates_date_and_prices():
    assert m.normalize(row())["modal_price"]==1100
    with pytest.raises(ValueError):m.normalize({**row(),"modal_price":"NaN"})
    with pytest.raises(ValueError):m.normalize({**row(),"modal_price":"1300"})
    with pytest.raises(ValueError):m.normalize({**row(),"arrival_date":"01/01/2099"})

def test_public_xml_validates_dataset_and_deduplicates():
    fields="".join(f"<{k}>{v}</{k}>" for k,v in row().items())
    xml=f"<result><index_name>9ef84268-d588-465a-a308-a864a43d0070</index_name><records><item>{fields}</item><item>{fields}</item></records></result>".encode()
    assert len(m.parse_public_xml(xml)["Telangana"])==1
    with pytest.raises(ValueError):m.parse_public_xml(b"<result><index_name>other</index_name></result>")
    with pytest.raises(ValueError):m.parse_public_xml(b'<!DOCTYPE foo><result/>')

def test_hourly_market_refresh_and_safe_stale_snapshot(tmp_path,monkeypatch):
    monkeypatch.setenv("MARKET_DB_PATH",str(tmp_path/"market.db"))
    monkeypatch.delenv("DATA_GOV_IN_API_KEY",raising=False)
    fake=m.normalize(row())
    with patch.object(m,"public_download",return_value={"Telangana":[fake],"Andhra Pradesh":[{**fake,"state":"Andhra Pradesh"}]}) as fetch:
        m.refresh("Telangana",10000)
        m.refresh("Andhra Pradesh",10001)
        assert fetch.call_count==1
    with patch.object(m,"public_download",side_effect=OSError("provider failure")) as fetch:
        m.refresh("Telangana",13601)
        assert fetch.call_count==1
    s=m.snapshot("Telangana")
    assert s["records"][0]["modal_price"]==1100 and s["status"]=="cached" and s["error"]
    assert s["last_fetched_at"]!=s["last_checked_at"]

def test_market_api_and_location_search(tmp_path,monkeypatch):
    monkeypatch.setenv("MARKET_DB_PATH",str(tmp_path/"market.db"))
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farm.db"))
    with patch.object(m,"public_download",return_value={"Telangana":[m.normalize(row())]}):
        r=api_request("GET","/api/v1/market/prices?state=Telangana")
        assert r.status_code==200 and r.json()["records"][0]["modal_price"]==1100
    with patch("app.api.locations.lookup",return_value=[{"label":"Warangal, Telangana, India","latitude":18,"longitude":79.58}]):
        r=api_request("GET","/api/v1/locations/search?q=Warangal")
        assert r.status_code==200 and r.json()["results"][0]["latitude"]==18
    assert api_request("GET","/api/v1/market/prices?state=Not-A-State").status_code==422

def test_met_mapping_precipitation_time():
    times=[]
    for h,value in enumerate((2,3,4)):
        times.append({"time":f"2025-01-01T0{h}:00:00Z","data":{"instant":{"details":{"air_temperature":20,"wind_speed":3}},"next_1_hours":{"details":{"precipitation_amount":value}}}})
    rows=mapped({"properties":{"timeseries":times}},17.5,78.5)
    assert rows[0]["precipitation_mm"] is None
    assert rows[1]["precipitation_mm"]==2 and rows[2]["precipitation_mm"]==3
    assert all(r["source"]=="MET Norway Locationforecast" and r["data_kind"]=="forecast" for r in rows)


def test_deployment_seed_is_cached_and_keeps_original_timestamp(tmp_path,monkeypatch):
    monkeypatch.setenv("MARKET_DB_PATH",str(tmp_path/"market.db"))
    monkeypatch.delenv("DATA_GOV_IN_API_KEY",raising=False)
    with patch.object(m,"public_download",side_effect=OSError("unavailable")):
        m.refresh("Telangana")
    result=m.snapshot("Telangana")
    assert result["status"]=="cached" and len(result["records"])==367
    assert result["last_fetched_at"]!=result["last_checked_at"] and "not live" in result["error"]
    assert all(r["arrival_date"]=="2026-12-28" for r in result["records"])
