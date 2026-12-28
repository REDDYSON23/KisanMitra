"""Search Indian place names using the public GeoNames-backed geocoding API."""
from functools import lru_cache
from math import isfinite
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import time
from threading import Lock
import os
from fastapi import APIRouter, HTTPException, Query, Request as IncomingRequest
from app.api.farms import attempt

router=APIRouter(prefix="/api/v1/locations",tags=["locations"])
@lru_cache(maxsize=256)
def lookup(query, bucket):
    url="https://geocoding-api.open-meteo.com/v1/search?"+urlencode({"name":query,"countryCode":"IN","count":10,"language":"en"})
    with urlopen(Request(url,headers={"User-Agent":"KisanMitra/0.4 https://github.com/REDDYSON23/KisanMitra"}),timeout=10) as r:
        raw=r.read(200001)
    if len(raw)>200000:raise ValueError("Geocoding result too large")
    data=json.loads(raw)
    if data.get("error"):raise ValueError("Geocoding unavailable")
    result=[]
    for item in data.get("results",[]):
        lat,lon=float(item["latitude"]),float(item["longitude"])
        if item.get("country_code")!="IN" or not (isfinite(lat) and isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):continue
        names=list(dict.fromkeys(x for x in (item.get("name"),item.get("admin2"),item.get("admin1"),"India") if x))
        result.append({"id":item["id"],"label":", ".join(names),"latitude":lat,"longitude":lon,"state":item.get("admin1"),"district":item.get("admin2")})
    return result
@router.get("/search")
def search(request:IncomingRequest,q:str=Query(min_length=2,max_length=100)):
    attempt("location:"+(request.client.host if request.client else "unknown"),limit=30)
    try:return {"results":lookup(q.strip(),int(time.time()//3600)),"source":"Open-Meteo / GeoNames"}
    except (OSError,ValueError,KeyError,TypeError):raise HTTPException(503,"Place search temporarily unavailable; GPS is still available.") from None


_reverse_lock=Lock()
_last_reverse=0.0
@lru_cache(maxsize=512)
def reverse_lookup(lat,lon,bucket):
    global _last_reverse
    with _reverse_lock:
        if time.monotonic()-_last_reverse<1.1:
            raise ValueError("Reverse lookup rate limited")
        _last_reverse=time.monotonic()
        # The browser location is rounded to a coarse grid for locality naming only.
        url="https://nominatim.openstreetmap.org/reverse?"+urlencode({"lat":lat,"lon":lon,"zoom":10,"format":"jsonv2","addressdetails":1,"accept-language":"en"})
        with urlopen(Request(url,headers={"User-Agent":"KisanMitra/0.4 https://github.com/REDDYSON23/KisanMitra","Accept":"application/json"}),timeout=8) as r:
            content=r.read(200001)
    if len(content)>200000:raise ValueError("Reverse geocoder response too large")
    data=json.loads(content);address=data.get("address",{})
    city=next((address.get(k) for k in ("city","town","village","municipality","county","state_district") if address.get(k)),None)
    state=address.get("state");country=address.get("country")
    label=", ".join(dict.fromkeys(x for x in (city,state,country) if x))
    if not label:raise ValueError("No locality found")
    return {"label":label,"state":state,"district":address.get("state_district"),"approximate":True,"source":"© OpenStreetMap contributors"}

@router.get("/reverse")
def reverse(request:IncomingRequest,latitude:float=Query(ge=-90,le=90),longitude:float=Query(ge=-180,le=180)):
    if os.getenv("REVERSE_GEOCODING","enabled")!="enabled":raise HTTPException(503,"Locality naming disabled.")
    attempt("reverse:"+(request.client.host if request.client else "unknown"),limit=30)
    try:return reverse_lookup(round(latitude,2),round(longitude,2),int(time.time()//86400))
    except (OSError,ValueError,KeyError,TypeError):raise HTTPException(503,"GPS is available; locality name could not be resolved.") from None
