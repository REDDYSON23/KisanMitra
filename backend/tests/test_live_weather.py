from datetime import datetime, timezone, timedelta
from io import BytesIO
import json
from PIL import Image
import pytest
from app.services import live_weather as service
from conftest import api_request

NOW=datetime(2026,12,28,11,0,tzinfo=timezone.utc)
def png(im):
    buff=BytesIO();im.save(buff,format="PNG");return buff.getvalue()

def test_tile_projection_roundtrip_and_bounds():
    x,y,u,v=service.tile_location(18,79.58)
    assert (x,y)==(92,57)
    assert service.inverse_tile(x,y,u,v)==pytest.approx((18,79.58))
    assert service.tile_location(85,180)[0]==127

def test_manifest_validates_host_and_paths_and_time():
    stamp=int(NOW.timestamp())
    data={"host":service.TILE_HOST,"radar":{"past":[
        {"time":stamp-1200,"path":"/v2/radar/abc"},
        {"time":stamp-600,"path":"/v2/radar/bcd"},
        {"time":stamp+5,"path":"/v2/radar/future"},
        {"time":stamp-100,"path":"https://bad.invalid/a"},
        {"time":stamp-9000,"path":"/v2/radar/old"}]}}
    assert service.metadata(data,NOW)==[(stamp-1200,"/v2/radar/abc"),(stamp-600,"/v2/radar/bcd")]
    with pytest.raises(ValueError):service.metadata({**data,"host":"https://bad.invalid"},NOW)

def test_empty_echo_is_not_zero_and_exact_colors_only():
    image=Image.new("RGBA",(512,512),(0,0,0,0))
    assert service.points(image,92,57,NOW.timestamp())==[]
    image.putpixel((2,2),(255,170,0,255)) # exact documented 40 dBZ color
    image.putpixel((6,2),(255,170,0,127)) # ambiguous/translucent
    rows=service.points(image,92,57,NOW.timestamp())
    assert len(rows)==1 and rows[0].reflectivity_dbz==40
    assert rows[0].longitude==pytest.approx(service.inverse_tile(92,57,2.5/512,2.5/512)[1])
    with pytest.raises(ValueError):service.rgba(png(Image.new("RGBA",(3,3))))

def test_radar_real_schema_and_no_bridging_empty_or_failed_frames(monkeypatch):
    # Synthetic test-only imagery, not used on any runtime endpoint.
    stamps=[int(NOW.timestamp())-1800,int(NOW.timestamp())-1200,int(NOW.timestamp())-600]
    paths=[f"/v2/radar/{i}" for i in range(3)]
    manifest={"host":service.TILE_HOST,"radar":{"past":[{"time":t,"path":p} for t,p in zip(stamps,paths)]}}
    blank=Image.new("RGBA",(512,512),(0,0,0,0))
    echo=blank.copy()
    for x in (2,6,10):
        for y in (2,6,10):echo.putpixel((x,y),(255,170,0,255))
    images={paths[0]:png(echo),paths[1]:png(blank),paths[2]:png(echo)}
    def fetch(url,limit):
        if url==service.RADAR_META:return json.dumps(manifest).encode()
        if "coverage" in url:return png(blank)
        return next(raw for path,raw in images.items() if path+"/" in url)
    monkeypatch.setattr(service,"fetch",fetch)
    monkeypatch.setattr(service,"utc",lambda stamp=None:NOW if stamp is None else datetime.fromtimestamp(stamp,timezone.utc))
    monkeypatch.setattr(service,"_cache",service.OrderedDict())
    r=service.radar(18,79.58)
    assert r["status"]=="recent" and r["coverage_at_location"] is True
    assert len(r["frames"])==3 and not r["tracks"]
    assert r["frames"][1]["echo_pixels"] is False
    assert r["frames"][0]["image"].startswith("data:image/png;base64,")
    service._cache.clear()
    images[paths[1]]=png(echo)
    r=service.radar(18,79.58)
    assert len(r["tracks"])==1 and r["tracks"][0]["extrapolation"]==[]
    assert r["tracks"][0]["frames"]==3

def test_catalog_rejects_invalid_and_future_geometry_and_does_not_invent_events():
    def geom(t,xy):return {"type":"Point","date":t.isoformat(),"coordinates":xy,"magnitudeValue":45,"magnitudeUnit":"kts"}
    data={"events":[{"id":"E1","title":"Test", "closed":None,"categories":[{"id":"severeStorms"}],"sources":[{"id":"test"}],
                     "geometry":[geom(NOW-timedelta(hours=1),[179,1]),geom(NOW-timedelta(hours=2),[178,1]),geom(NOW+timedelta(hours=1),[180,1]),geom(NOW,[500,1])]},
                    {"id":"E2","closed":"2026-12-27","categories":[{"id":"severeStorms"}],"geometry":[]},
                    {"id":"E3","closed":None,"categories":[{"id":"wildfires"}],"geometry":[geom(NOW,[10,10])]}]}
    events=service.event_catalog(data,NOW)
    assert len(events)==1 and len(events[0]["points"])==2
    assert events[0]["points"][0]["longitude"]==178
    assert service.event_catalog({"events":[]},NOW)==[]

def test_endpoints_report_failure_and_validate_lat_lon(monkeypatch):
    from app.api import live_weather as api
    def fail(*args):raise OSError("connector down")
    monkeypatch.setattr(api,"radar",fail)
    monkeypatch.setattr(api,"storms",fail)
    assert api_request("GET","/api/v1/weather-live/radar?latitude=18&longitude=79.58").status_code==503
    assert api_request("GET","/api/v1/weather-live/radar?latitude=91&longitude=79.58").status_code==422
    assert api_request("GET","/api/v1/weather-live/storms").status_code==503
