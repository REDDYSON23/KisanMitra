from datetime import datetime, timezone, timedelta
from io import BytesIO
from PIL import Image, PngImagePlugin
import pytest
from app.providers.iem_radar import decode_frame, validate_bounds, IEMRadarProvider, WORLD, LIVE
from app.providers.base import ProviderConnectionError
from app.providers.registry import provider_from_environment
from app.services.radar_validation import evaluate
from app.schemas.observations import RadarObservation

WORLD_BYTES=b"0.01\n0\n0\n-0.01\n-126\n50\n"
BOUNDS=(37,37.08,-86,-85.92)

def png(stamp, bad=False):
    image=Image.new("P",(6000,2600))
    image.putpalette([0]*768)
    image.putpixel((4000,1300),23 if bad else 15)
    image.putpixel((4004,1300),16)
    info=PngImagePlugin.PngInfo();info.add_text("gentime",stamp.isoformat())
    f=BytesIO();image.save(f,format="PNG",pnginfo=info);return f.getvalue()

def test_palette_mapping_and_world_transform():
    t=datetime.now(timezone.utc)
    stamp,rows=decode_frame(png(t),WORLD_BYTES,BOUNDS,t)
    assert stamp==t
    assert any(r["longitude"]==-86 and r["latitude"]==37 and r["reflectivity_dbz"]==40 for r in rows)
    assert any(r["reflectivity_dbz"]==45 for r in rows)
    assert any(r["reflectivity_dbz"] is None for r in rows)
    with pytest.raises(ValueError):decode_frame(png(t),b"bad",BOUNDS)
    with pytest.raises(ValueError):decode_frame(png(t,bad=True),WORLD_BYTES,BOUNDS)
    with pytest.raises(ValueError):decode_frame(png(t),WORLD_BYTES,BOUNDS,t+timedelta(hours=1))

def test_us_only_provider_and_stale(monkeypatch):
    with pytest.raises(ValueError):validate_bounds((17,18,78,79))
    monkeypatch.setenv("RADAR_PROVIDER","iem_nexrad_research")
    monkeypatch.setenv("IEM_RADAR_BOUNDS","37,37.08,-86,-85.92")
    provider=provider_from_environment("radar")
    assert isinstance(provider,IEMRadarProvider)
    assert "not India" in provider.metadata.geographic_coverage["description"]
    t=datetime.now(timezone.utc)-timedelta(minutes=2)
    monkeypatch.setattr("app.providers.iem_radar.get_bytes",lambda url,*_: WORLD_BYTES if url==WORLD else png(t))
    rows=provider.fetch_records()
    assert len(rows)==2 and all(r["reflectivity_dbz"]>=40 for r in rows)
    monkeypatch.setattr("app.providers.iem_radar.get_bytes",lambda url,*_: WORLD_BYTES if url==WORLD else png(t-timedelta(hours=1)))
    with pytest.raises(ProviderConnectionError):provider.fetch_records()

def test_future_scoring_reports_unmatched_and_stationary():
    start=datetime(2025,1,1,tzinfo=timezone.utc);frames={}
    for i in range(5):
        t=start+timedelta(minutes=5*i)
        frames[t]=[RadarObservation(timestamp=t,latitude=37,longitude=-86+.01*i,source="test fixture",
             product="reflectivity",reflectivity_dbz=45,units={"reflectivity_dbz":"dBZ"})]
    result=evaluate(frames)
    assert result["15"]["matched"]==1 and result["15"]["unmatched"]==0
    assert result["15"]["mean_centroid_error_km"]<result["15"]["stationary_mean_centroid_error_km"]
    assert result["30"]["matched"]==0 and result["30"]["mean_centroid_error_km"] is None
