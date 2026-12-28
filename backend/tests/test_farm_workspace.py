from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from conftest import api_request
from app.services.baseline import evaluate
from app.services.farm_weather import planning
from app.api.farms import password_hash

def test_password_hash_salt():
    a=password_hash("long-password")
    b=password_hash("long-password")
    assert a!=b and a==password_hash("long-password",a.split(":")[0])

def test_account_farm_isolation_and_logout(tmp_path,monkeypatch):
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farms.db"))
    def account(email):
        r=api_request("POST","/api/v1/farm/register",json={"email":email,"password":"a-long-password"})
        assert r.status_code==201,r.text
        return {"Authorization":"Bearer "+r.json()["token"]}
    a=account("a@example.org"); b=account("b@example.org")
    r=api_request("POST","/api/v1/farm/farms",headers=a,json={"name":"Farm A","latitude":17,"longitude":78,"crop":"paddy"})
    assert r.status_code==201,r.text
    id=r.json()["id"]
    assert api_request("GET","/api/v1/farm/farms",headers=b).json()==[]
    assert api_request("DELETE",f"/api/v1/farm/farms/{id}",headers=b).status_code==404
    assert api_request("GET","/api/v1/farm/farms",headers=a).json()[0]["id"]==id
    assert api_request("POST","/api/v1/farm/logout",headers=a).status_code==204
    assert api_request("GET","/api/v1/farm/farms",headers=a).status_code==401

def test_rules_and_baseline():
    assert planning([],"paddy")["rain_mm"] is None
    r=planning([{"precipitation_mm":12,"wind_speed_m_s":9}],"maize")
    assert r["flags"]==["rain","wind"]
    t=datetime(2025,1,1,tzinfo=timezone.utc)
    result=evaluate([(t+timedelta(hours=i),2.0) for i in range(30)])
    assert result["persistence_mae_mm"]==0 and not result["operationally_validated"]

def test_forecast_error_not_demo(tmp_path,monkeypatch):
    from app.providers.base import ProviderConnectionError
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farms.db"))
    with patch("app.api.farms.forecast",side_effect=ProviderConnectionError("offline")):
        r=api_request("POST","/api/v1/farm/forecast",json={"latitude":17,"longitude":78})
    assert r.status_code==503

def test_forecast_filters_and_real_shape():
    from app.services.farm_weather import forecast
    now=datetime(2025,1,1,10,5,tzinfo=timezone.utc)
    class Fake:
        def fetch_records(self):
            return [{"latitude":17,"longitude":78,"timestamp":t.isoformat(),"forecast_valid_time":t.isoformat(),"source":"fixture","units":{"precipitation_mm":"mm"},"data_kind":"forecast","precipitation_mm":2} for t in [now-timedelta(minutes=5),now+timedelta(minutes=55),now+timedelta(hours=25)]]
    rows=forecast(17,78,now,Fake())
    assert len(rows)==1 and rows[0]["precipitation_mm"]==2

def test_storm_association():
    from app.services.storms import associate
    from app.schemas.observations import RadarObservation
    now=datetime(2025,1,1,12,tzinfo=timezone.utc)
    def point(t,lon):
        return RadarObservation(latitude=17,longitude=lon,timestamp=t,source="fixture",product="reflectivity",units={"reflectivity_dbz":"dBZ"},reflectivity_dbz=45)
    assert associate([point(now,78)],now)==[]
    tracks=associate([point(now-timedelta(minutes=15),78),point(now,78.05)],now)
    assert len(tracks)==1 and 20<tracks[0]["speed_kmh"]<25

def test_saved_check_and_persisted_alert_dedup(tmp_path,monkeypatch):
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farms.db"))
    r=api_request("POST","/api/v1/farm/register",json={"email":"farmer@example.org","password":"a-long-password"})
    h={"Authorization":"Bearer "+r.json()["token"]}
    farm=api_request("POST","/api/v1/farm/farms",headers=h,json={"name":"A","latitude":17,"longitude":78,"crop":"paddy"}).json()
    with patch("app.api.farms.forecast",return_value=[{"precipitation_mm":12,"wind_speed_m_s":9}]):
        for _ in range(2):
            assert api_request("POST",f"/api/v1/farm/farms/{farm['id']}/check",headers=h).status_code==200
    assert len(api_request("GET","/api/v1/farm/alerts",headers=h).json())==2
    assert api_request("POST","/api/v1/farm/reports",headers=h,json={"description":"Drainage inspected"}).status_code==201
    r=api_request("POST","/api/v1/farm/login",json={"email":"farmer@example.org","password":"a-long-password"})
    assert r.status_code==200
    assert len(api_request("GET","/api/v1/farm/reports",headers={"Authorization":"Bearer "+r.json()["token"]}).json())==1

def test_farm_update_and_validation(tmp_path,monkeypatch):
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farms.db"))
    def account(email):
        r=api_request("POST","/api/v1/farm/register",json={"email":email,"password":"a-long-password"})
        return {"Authorization":"Bearer "+r.json()["token"]}
    a=account("owner@example.org"); b=account("other@example.org")
    payload={"name":"North field","latitude":18,"longitude":79,"crop":"paddy","crop_stage":"seedling","area_acres":2.5,"location_label":"Warangal"}
    created=api_request("POST","/api/v1/farm/farms",headers=a,json=payload)
    assert created.status_code==201,created.text
    path="/api/v1/farm/farms/"+str(created.json()["id"])
    updated={**payload,"name":"South field","crop":"maize","crop_stage":"flowering","area_acres":3}
    assert api_request("PUT",path,headers=b,json=updated).status_code==404
    r=api_request("PUT",path,headers=a,json=updated)
    assert r.status_code==200,r.text
    assert r.json()["crop_stage"]=="flowering"
    assert api_request("GET","/api/v1/farm/farms",headers=a).json()[0]["area_acres"]==3
    assert api_request("PUT",path,headers=a,json={**updated,"area_acres":-1}).status_code==422
    assert api_request("PUT",path,headers=a,json={**updated,"crop_stage":"invalid"}).status_code==422

def test_provider_cache_preserves_source_timestamp():
    from app.providers import met_forecast as m
    p=m.ResilientWeatherProvider(18,79)
    key=(18.123,79.123)
    rows=[{"source":"fixture"}]
    with m._lock:
        try:
            p._save(key,m.time.time()+1800,rows)
            stamp=rows[0]["provider_retrieved_at"]
            assert p._cached(key,"provider_cache")[0]["provider_retrieved_at"]==stamp
            assert p._stale(key,m.time.time()+3600)[0]["provider_cache_status"]=="stale_fallback"
            assert p._stale(key,m.time.time()+7300) is None
        finally:
            m._cache.pop(key,None)

def test_expanded_farm_crop_catalog_and_generic_planning(tmp_path,monkeypatch):
    from pathlib import Path
    from typing import get_args
    import re
    from app.api.farms import Crop, Point
    monkeypatch.setenv("FARM_DB_PATH",str(tmp_path/"farms.db"))
    frontend=(Path(__file__).resolve().parents[2]/"src/data/farmCrops.js").read_text()
    crop_ids=set(re.findall(r"^ (\w+):crop\(",frontend,re.M))
    assert crop_ids==set(get_args(Crop)) and len(crop_ids)==39
    for crop in crop_ids:
        assert Point(latitude=17,longitude=78,crop=crop).crop==crop
    r=api_request("POST","/api/v1/farm/register",json={"email":"crop-owner@example.org","password":"a-long-password"})
    h={"Authorization":"Bearer "+r.json()["token"]}
    data={"name":"Vegetable field","latitude":17,"longitude":78,"crop":"tomato","crop_stage":"flowering","area_acres":1.5}
    saved=api_request("POST","/api/v1/farm/farms",headers=h,json=data)
    assert saved.status_code==201,saved.text
    assert api_request("GET","/api/v1/farm/farms",headers=h).json()[0]["crop"]=="tomato"
    assert api_request("PUT",f"/api/v1/farm/farms/{saved.json()['id']}",headers=h,json={**data,"crop":"other"}).status_code==200
    with patch("app.api.farms.forecast",return_value=[{"precipitation_mm":12,"wind_speed_m_s":9}]):
        response=api_request("POST","/api/v1/farm/forecast",json={"latitude":17,"longitude":78,"crop":"tomato"})
        assert response.status_code==200
        assert response.json()["planning"]["crop"]=="tomato"
        assert response.json()["planning"]["flags"]==["rain","wind"]
    assert api_request("POST","/api/v1/farm/farms",headers=h,json={**data,"crop":"invalid"}).status_code==422
