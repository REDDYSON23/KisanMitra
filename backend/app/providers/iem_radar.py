"""Opt-in IEM NEXRAD mosaic research adapter, continental US only."""
from datetime import datetime, timezone, timedelta
from io import BytesIO
from urllib.request import Request, urlopen
from PIL import Image
from app.providers.base import ProviderAdapter, ProviderConnectionError, ProviderMetadata

ROOT="https://mesonet.agron.iastate.edu"
LIVE=ROOT+"/data/gis/images/4326/USCOMP/n0r_0.png"
WORLD=ROOT+"/data/gis/images/4326/USCOMP/n0r_0.wld"
SOURCE="IEM NEXRAD N0R (US research)"
DEFAULT_BOUNDS=(37.0,38.2,-86.0,-84.8)
STEP=4

def get_bytes(url, limit=4_000_000):
    with urlopen(Request(url,headers={"User-Agent":"KisanMitra-research/0.3"}),timeout=20) as response:
        data=response.read(limit+1)
    if len(data)>limit:
        raise ValueError("IEM response too large")
    return data

def validate_bounds(bounds):
    south,north,west,east=map(float,bounds)
    if not (25<=south<north<=49 and -124<=west<east<=-67 and north-south<=1.21 and east-west<=1.21):
        raise ValueError("IEM research bounds must be within continental US and span at most 1.2 degrees.")
    return south,north,west,east

def archive_url(stamp):
    return ROOT+stamp.strftime("/archive/data/%Y/%m/%d/GIS/uscomp/n0r_%Y%m%d%H%M.png")

def decode_frame(data,world,bounds,expected=None):
    south,north,west,east=validate_bounds(bounds)
    transform=[float(x) for x in world.decode("ascii").split()]
    if transform!=[0.01,0.0,0.0,-0.01,-126.0,50.0]:
        raise ValueError("Unexpected N0R geographic transform")
    with Image.open(BytesIO(data)) as image:
        if image.size!=(6000,2600) or image.mode!="P":
            raise ValueError("Unexpected N0R image layout")
        stamp=datetime.fromisoformat(image.info["gentime"].replace("Z","+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("Missing UTC timestamp")
        stamp=stamp.astimezone(timezone.utc)
        if expected is not None and abs(stamp-expected)>timedelta(minutes=5):
            raise ValueError("Radar generation time does not match requested archive frame")
        # Sample one actual pixel every 0.04 degrees; index 0 is ambiguous
        # (no coverage or no return), not measured zero reflectivity.
        pixels=image.load()
        rows=[]
        for y in range(0,2600,STEP):
            lat=round(50-y*.01,2)
            if not south<=lat<=north:continue
            for x in range(0,6000,STEP):
                lon=round(-126+x*.01,2)
                if not west<=lon<=east:continue
                index=pixels[x,y]
                if not 0<=index<=22:
                    raise ValueError("Unexpected N0R reflectivity index")
                rows.append({"timestamp":stamp.isoformat(),"source":SOURCE,"station_id":"CONUS_MOSAIC",
                    "product":"N0R base reflectivity, 0.04-degree subsample","latitude":lat,"longitude":lon,
                    "reflectivity_dbz":(index-7)*5 if index else None,"units":{"reflectivity_dbz":"dBZ"}})
    return stamp,rows

class IEMRadarProvider(ProviderAdapter):
    def __init__(self,bounds=DEFAULT_BOUNDS):
        self.bounds=validate_bounds(bounds)
        s,n,w,e=self.bounds
        self.metadata=ProviderMetadata(source_type="radar",provider_name="iem_nexrad_research",data_source=LIVE,
            data_format="Palette-indexed NEXRAD mosaic PNG (IEM)",geographic_coverage={"south":s,"north":n,"west":w,"east":e,
            "description":"Continental US research sample only; not India"},update_interval_seconds=300,freshness_seconds=1200)
    def fetch_records(self,**query):
        try:
            now=datetime.now(timezone.utc)
            stamp,rows=decode_frame(get_bytes(LIVE),get_bytes(WORLD,1000),self.bounds)
            if not timedelta(0)<=now-stamp<=timedelta(minutes=20):
                raise ValueError("IEM radar frame is stale or future-dated")
            strong=[r for r in rows if r["reflectivity_dbz"] is not None and r["reflectivity_dbz"]>=40]
            # Retain one real sampled pixel if no strong echo was seen; no claim of clear skies.
            return strong or rows[:1]
        except (OSError,ValueError,KeyError,TypeError) as exc:
            raise ProviderConnectionError("IEM NEXRAD radar frame unavailable or invalid") from exc
    def test_connection(self):
        self.fetch_records()
