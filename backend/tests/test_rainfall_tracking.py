from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from conftest import api_request
from app.schemas.observations import RadarObservation
from app.services.rainfall_model import load_model, nowcast, hourly_rows, CoverageError
from app.services.storms import associate

NOW=datetime(2025,1,2,12,tzinfo=timezone.utc)

def payload():
    times=[NOW+timedelta(hours=i) for i in range(-25,4)]
    return {"utc_offset_seconds":0,"hourly_units":{"precipitation":"mm"},
            "hourly":{"time":[t.isoformat() for t in times],"precipitation":[1.0 if t<=NOW else 99.0 for t in times]}}

def test_artifact_is_chronological_and_reports_comparators():
    m=load_model()
    assert m["dataset"]["hourly_rows"]==26304
    assert m["train_samples"]==17518 and m["test_samples"]==8758
    assert m["test_start"].startswith("2025-01-01")
    assert len(m["dataset"]["sha256"])==64
    assert not m["operationally_validated"]
    for h in ("1","2","3"):
        assert set(m["evaluation"][h])=={"ridge","persistence","climatology"}
        assert m["evaluation"][h]["ridge"]["samples"]==8758
        assert m["evaluation"][h]["ridge"]["rmse_mm"]>=0

def test_inference_excludes_future_and_rejects_outside_scope():
    m=load_model()
    r=nowcast(17.5,78.5,m,NOW,fetch=lambda *_:payload())
    assert len(r["forecast"])==3 and r["input_as_of"]==NOW.isoformat()
    assert all(row["persistence_mm"]==1 and row["precipitation_mm"]>=0 for row in r["forecast"])
    with pytest.raises(CoverageError):
        nowcast(0,0,m,NOW,fetch=lambda *_:pytest.fail("Outside coverage should not fetch"))
    with pytest.raises(ValueError,match="stale"):
        nowcast(17.5,78.5,m,NOW+timedelta(days=1),fetch=lambda *_:payload())

def test_invalid_hourly_data():
    p=payload();p["hourly"]["precipitation"][4]=None
    with pytest.raises(ValueError):hourly_rows(p)

def test_model_api():
    response=api_request("GET","/api/v1/rainfall/model")
    assert response.status_code==200 and response.json()["test_samples"]==8758
    assert api_request("GET","/api/v1/rainfall/nowcast?latitude=0&longitude=0").status_code==422
    with patch("app.api.rainfall.nowcast",return_value={"forecast":[],"operationally_validated":False}):
        assert api_request("GET","/api/v1/rainfall/nowcast?latitude=17.5&longitude=78.5").status_code==200
    with patch("app.api.rainfall.nowcast",side_effect=ValueError("provider malformed")):
        assert api_request("GET","/api/v1/rainfall/nowcast?latitude=17.5&longitude=78.5").status_code==503

def point(t,lon,dbz=45,station="A",lat=17):
    return RadarObservation(latitude=lat,longitude=lon,timestamp=t,source="fixture",product="reflectivity",
        station_id=station,units={"reflectivity_dbz":"dBZ"},reflectivity_dbz=dbz)

def test_tracker_clusters_and_projects_three_frames():
    rows=[]
    for i in range(3):
        t=NOW-timedelta(minutes=(2-i)*10)
        rows.extend([point(t,78+i*.02),point(t,78.01+i*.02,50),point(t,78.01+i*.02,42)])
    track,=associate(rows,NOW)
    assert track["frames"]==3 and track["point_count"]==2 and track["dbz"]==50
    assert 10<track["speed_kmh"]<20 and 80<track["bearing_deg"]<100
    assert [p["minutes"] for p in track["extrapolation"]]==[15,30]
    assert track["extrapolation"][1]["position"][1]>track["to"][1]

def test_tracker_rejects_stale_different_station_clear_and_future_frames():
    old=NOW-timedelta(minutes=10)
    assert not associate([point(old,78),point(NOW,78.02,station="B")],NOW)
    assert not associate([point(old,78),point(NOW-timedelta(minutes=5),78,dbz=15),point(NOW,78.02)],NOW)
    assert not associate([point(NOW-timedelta(minutes=50),78),point(NOW-timedelta(minutes=30),78.02)],NOW)
    assert not associate([point(NOW,78),point(NOW+timedelta(minutes=10),78.02)],NOW)
    assert not associate([point(old,78),point(NOW,79)],NOW)

def test_empty_radar_api_explicit():
    r=api_request("GET","/api/v1/storm-tracks")
    assert r.status_code==200 and r.json()["mode"]=="unavailable" and r.json()["tracks"]==[]
