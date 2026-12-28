"""Bounded live weather imagery and catalog adapters (no demo fallback).

RainViewer composite timestamps are frame generation times, not individual
radar scan times. Motion derived from rendered pixels is a research estimate.
"""
from base64 import b64encode
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from io import BytesIO
from math import asinh, atan, tan, sinh, radians, degrees, pi, floor, isfinite
import json
import re
import time
from threading import RLock
from urllib.request import Request, urlopen

from PIL import Image
from app.schemas.observations import RadarObservation
from app.services.storms import associate

RADAR_META="https://api.rainviewer.com/public/weather-maps.json"
TILE_HOST="https://tilecache.rainviewer.com"
EONET="https://eonet.gsfc.nasa.gov/api/v3/events?category=severeStorms&status=open&days=14&limit=30"
SOURCE="RainViewer composite radar"
ZOOM=7
SIZE=512
# RainViewer Universal Blue rain-only palette, exact unambiguous 40–64 dBZ
# https://www.rainviewer.com/api/color-schemes.html (snow disabled).
# White/green extremes are omitted to avoid cross-palette ambiguity.
STRONG={tuple(bytes.fromhex(c)):40+i for i,c in enumerate((
    "ffaa00ff","ff9f00ff","ff9500ff","ff8b00ff","ff8100ff","ff4400ff",
    "f23600ff","e62800ff","d91b00ff","cd0d00ff","c10000ff","a80000ff",
    "8f0000ff","760000ff","5d0000ff","ffaaffff","ff9fffff","ff95ffff",
    "ff8bffff","ff81ffff","ff77ffff","ff6cffff","ff62ffff","ff58ffff","ff4effff"))}
_lock=RLock()
_cache=OrderedDict()
_budget=[]


def utc(stamp=None):
    return datetime.fromtimestamp(stamp,timezone.utc) if stamp is not None else datetime.now(timezone.utc)


def fetch(url,limit):
    with _lock:
        now=time.monotonic()
        _budget[:]=[t for t in _budget if now-t<60]
        if len(_budget)>=55:raise OSError("Public imagery request budget reached")
        _budget.append(now)
    with urlopen(Request(url,headers={"User-Agent":"KisanMitra/0.5 https://github.com/REDDYSON23/KisanMitra","Accept":"*/*"}),timeout=8) as r:
        value=r.read(limit+1)
    if len(value)>limit:raise ValueError("Provider response exceeded size limit")
    return value


def cached(key,ttl,load):
    # Bound cache memory and prevent simultaneous duplicate upstream calls.
    # The request budgets lock is separate from the cache lock.
    with _cache_lock:
        t=time.monotonic()
        if key in _cache and t-_cache[key][0]<ttl:
            _cache.move_to_end(key)
            return _cache[key][1]
        result=load()
        _cache[key]=(time.monotonic(),result)
        while len(_cache)>16:_cache.popitem(last=False)
        return result

_cache_lock=RLock()


def tile_location(lat,lon,z=ZOOM):
    n=2**z
    lat=max(-85.05112878,min(85.05112878,lat))
    x=max(0,min(n-1e-8,(lon+180)/360*n))
    y=max(0,min(n-1e-8,(1-asinh(tan(radians(lat)))/pi)/2*n))
    return floor(x),floor(y),x-floor(x),y-floor(y)


def inverse_tile(x,y,px,py,z=ZOOM):
    n=2**z
    return degrees(atan(sinh(pi*(1-2*(y+py)/n)))),(x+px)/n*360-180


def metadata(data,now):
    if not isinstance(data,dict) or data.get("host")!=TILE_HOST:raise ValueError("Unexpected radar tile host")
    valid={}
    radar=data.get("radar")
    if not isinstance(radar,dict) or not isinstance(radar.get("past"),list):raise ValueError("Invalid radar timeline")
    for frame in radar["past"]:
        if not isinstance(frame,dict):continue
        stamp,path=frame.get("time"),frame.get("path")
        if isinstance(stamp,int) and now.timestamp()-7200<=stamp<=now.timestamp() and isinstance(path,str) and re.fullmatch(r"/v2/radar/[A-Za-z0-9_-]{1,64}",path):
            valid[stamp]=path
    if not valid:raise ValueError("No recent radar frames")
    # Four chronological frames, approximately the latest 30 minutes.
    return sorted(valid.items())[-4:]


def rgba(raw):
    with Image.open(BytesIO(raw)) as img:
        if img.format!="PNG" or img.size!=(SIZE,SIZE):raise ValueError("Invalid radar tile")
        return img.convert("RGBA")


def points(image,x,y,stamp):
    rows=[]
    pixels=image.load()
    # ~2.4 km grid at equator; no interpolation, no unknown palette values.
    for py in range(2,SIZE,4):
        for px in range(2,SIZE,4):
            dbz=STRONG.get(pixels[px,py])
            if dbz is None:continue
            lat,lon=inverse_tile(x,y,(px+.5)/SIZE,(py+.5)/SIZE)
            rows.append(RadarObservation(latitude=lat,longitude=lon,timestamp=utc(stamp),source=SOURCE,product="Rendered 40–64 dBZ composite samples",station_id=f"tile-{x}-{y}",units={"reflectivity_dbz":"dBZ"},reflectivity_dbz=dbz))
    return rows


def load_tile(x,y):
    frames=cached("manifest",180,lambda: metadata(json.loads(fetch(RADAR_META,150_000)),utc()))
    def frame_data(item):
        stamp,path=item
        raw=fetch(f"{TILE_HOST}{path}/{SIZE}/{ZOOM}/{x}/{y}/2/0_0.png",400_000)
        img=rgba(raw)
        return {"time":utc(stamp).isoformat(),"image":"data:image/png;base64,"+b64encode(raw).decode(),"echo_pixels":img.getchannel("A").getbbox() is not None}, points(img,x,y,stamp)
    # Request only four frames and one optional coverage mask, with bounded parallelism.
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs=[pool.submit(frame_data,f) for f in frames]
        mask_job=pool.submit(fetch,f"{TILE_HOST}/v2/coverage/0/{SIZE}/{ZOOM}/{x}/{y}/0/0_0.png",400_000)
        results=[]
        failed=0
        for job in jobs:
            try:results.append(job.result())
            except (OSError,ValueError,TypeError,KeyError):failed+=1
        try:mask=rgba(mask_job.result()).getchannel("A")
        except (OSError,ValueError,TypeError,KeyError):mask=None
    if not results:raise OSError("Radar tiles unavailable")
    now=utc()
    latest=utc(frames[-1][0])
    # Keep only a contiguous suffix of nonempty frames. An omitted frame
    # must never be interpreted as a continuing echo.
    contiguous=[]
    for frame,rows in results:
        if not rows or len(rows)>4000:
            contiguous=[]
        else:
            contiguous.append(rows)
    all_rows=[p for rows in contiguous for p in rows]
    # No bridging missing frames, no projections from composite timestamps;
    # no point-only noise tracks; tracks must end in the most recent frame.
    tracks=[]
    if not failed and len(contiguous)>=2 and timedelta(0)<=now-latest<=timedelta(minutes=20):
        tracks=[{**t,"extrapolation":[]} for t in associate(all_rows,now) if t["point_count"]>=3 and t["to_time"]==latest.isoformat()]
    # Do not expose candidate pixels on the public response.
    return {"source":SOURCE,"zoom":ZOOM,"x":x,"y":y,"frames":[v for v,_ in results],
            "tracks":tracks[:25],"failed_frames":failed,"checked_at":utc().isoformat(),
            "latest_frame":results[-1][0]["time"],"coverage_fraction":None if mask is None else round(mask.histogram()[0]/(SIZE*SIZE),3)},mask


def radar(lat,lon):
    x,y,px,py=tile_location(lat,lon)
    result,mask=cached(("radar",x,y),240,lambda:load_tile(x,y))
    age=(utc()-datetime.fromisoformat(result["latest_frame"])).total_seconds()/60
    return {**result,"status":"recent" if 0<=age<=20 else "delayed" if 20<age<=120 else "expired",
            "tracks":result["tracks"] if 0<=age<=20 else [],
            "selected_pixel":{"x":px,"y":py},"coverage_at_location":None if mask is None else mask.getpixel((min(SIZE-1,int(px*SIZE)),min(SIZE-1,int(py*SIZE))))==0}


def event_catalog(data,now):
    if not isinstance(data,dict) or not isinstance(data.get("events"),list):raise ValueError("Invalid EONET response")
    events=[]
    for event in data["events"][:30]:
        if not isinstance(event,dict) or event.get("closed") is not None:continue
        if "severeStorms" not in [c.get("id") for c in (event.get("categories") or []) if isinstance(c,dict)]:continue
        if not isinstance(event.get("geometry"),list) or not event.get("id"):continue
        items=[]
        for g in event.get("geometry",[]):
            try:
                if g["type"]!="Point":continue
                lon,lat=map(float,g["coordinates"])
                stamp=datetime.fromisoformat(g["date"].replace("Z","+00:00"))
                if stamp.tzinfo is None or stamp>now or not (-90<=lat<=90 and -180<=lon<=180):continue
                magnitude=g.get("magnitudeValue")
                if not isinstance(magnitude,(int,float)) or not isfinite(magnitude):magnitude=None
                items.append({"latitude":lat,"longitude":lon,"time":stamp.astimezone(timezone.utc).isoformat(),"magnitude":magnitude,"unit":str(g.get("magnitudeUnit") or "")[:30]})
            except (ValueError,KeyError,TypeError):continue
        if not items:continue
        items=sorted(items,key=lambda g:g["time"])[-60:]
        # Catalog events may remain open after their last position, expose actual age.
        events.append({"id":str(event.get("id",""))[:100],"title":str(event.get("title","Unnamed event"))[:200],
                       "points":items,"sources":[str(s.get("id",""))[:40] for s in (event.get("sources") or []) if isinstance(s,dict)][:6]})
    return sorted(events,key=lambda e:e["points"][-1]["time"],reverse=True)


def storms():
    return cached("storms",600,lambda:{"source":"NASA EONET severe storms catalog","checked_at":utc().isoformat(),
                 "events":event_catalog(json.loads(fetch(EONET,750_000)),utc())})
