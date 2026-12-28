"""Daily AGMARKNET data, hourly refresh, atomic local snapshot and truthful freshness."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from threading import Lock
from contextlib import contextmanager
from urllib.request import Request,urlopen
from urllib.parse import urlencode,urlsplit,parse_qs
import re,html,xml.etree.ElementTree as ET
import sqlite3, json, os, time, math, gzip

SOURCE="AGMARKNET / data.gov.in"
URL="https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
PORTAL="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi"
INTERVAL=3600
LOCK=Lock()

def configured_states():
    return list(dict.fromkeys(x.strip() for x in os.getenv("MARKET_STATES","Telangana,Andhra Pradesh").split(",") if x.strip()))[:5]

def states():
    with db() as c:
        found=[r["state"] for r in c.execute("SELECT state FROM snapshots WHERE state!='__public__' AND fetched IS NOT NULL ORDER BY state")]
    return list(dict.fromkeys(configured_states()+found))

def public_download():
    """Follow the dataset's own published download link, not an undisclosed API key."""
    headers={"User-Agent":"KisanMitra/0.4 https://github.com/REDDYSON23/KisanMitra"}
    with urlopen(Request(PORTAL,headers=headers),timeout=15) as r:raw=r.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError("Dataset page too large")
    # The official dataset exposes its download URL as field_datafile_url.
    match=re.search(r'field_datafile_url:"([^"]+)"',raw.decode("utf-8"))
    if not match:raise ValueError("Official download URL unavailable")
    url=html.unescape(match.group(1).replace(r"\u002F","/"))
    parts=urlsplit(url);params=parse_qs(parts.query)
    if (parts.scheme!="https" or parts.netloc!="api.data.gov.in" or parts.path!=urlsplit(URL).path
          or params.get("offset")!=["0"] or params.get("limit")!=["all"]):
        raise ValueError("Official link format changed")
    with urlopen(Request(url,headers=headers),timeout=25) as r:content=r.read(16_000_001)
    return parse_public_xml(content)

def parse_public_xml(content):
    if len(content)>16_000_000 or b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
        raise ValueError("Unsafe or oversized market XML")
    root=ET.fromstring(content)
    if root.tag!="result" or root.findtext("index_name")!="9ef84268-d588-465a-a308-a864a43d0070":raise ValueError("Unexpected market feed")
    groups={};seen=set()
    for item in root.findall("./records/item"):
        try:row=normalize({child.tag:child.text for child in item})
        except (ValueError,TypeError,KeyError):continue
        token=tuple(row.values())
        if token in seen:continue
        seen.add(token);groups.setdefault(row["state"],[]).append(row)
    if not groups:raise ValueError("No valid published market rows")
    return groups

@contextmanager
def db():
    path=Path(os.getenv("MARKET_DB_PATH","./data/market.sqlite3"));path.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(path,timeout=10);c.row_factory=sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS snapshots(state TEXT PRIMARY KEY, checked REAL NOT NULL, fetched REAL, rows TEXT NOT NULL, error TEXT)")
    try:
        with c:yield c
    finally:c.close()

def normalize(item):
    fields={str(k).lower().replace(" ","_"):v for k,v in item.items()}
    result={k:str(fields.get(k) or "").strip()[:150] for k in ("state","district","market","commodity","variety","grade")}
    if not all(result[k] for k in ("state","district","market","commodity")):raise ValueError("Missing price identifiers")
    stamp=str(fields.get("arrival_date",""))
    for fmt in ("%d/%m/%Y","%Y-%m-%d","%d-%m-%Y"):
        try:result["arrival_date"]=datetime.strptime(stamp,fmt).date().isoformat();break
        except ValueError:pass
    else:raise ValueError("Invalid arrival date")
    if result["arrival_date"]>datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat():raise ValueError("Future market date")
    for k in ("min_price","max_price","modal_price"):
        value=float(str(fields[k]).replace(",",""))
        if not math.isfinite(value) or value<=0:raise ValueError("Invalid price")
        result[k]=value
    if not result["min_price"]<=result["modal_price"]<=result["max_price"]:raise ValueError("Invalid price range")
    return result

def fetch_state(state,key):
    records=[];seen=set()
    for offset in range(0,6000,500):
        url=URL+"?"+urlencode({"api-key":key,"format":"json","limit":500,"offset":offset,"filters[state.keyword]":state})
        with urlopen(Request(url,headers={"Accept":"application/json","User-Agent":"KisanMitra/0.4"}),timeout=20) as r:
            raw=r.read(4_000_001)
        if len(raw)>4_000_000:raise ValueError("Market response too large")
        data=json.loads(raw);items=data.get("records")
        if not isinstance(items,list):raise ValueError("Invalid market response")
        for item in items:
            try:row=normalize(item)
            except (ValueError,TypeError,KeyError):continue
            if row["state"].casefold()!=state.casefold():continue
            token=tuple(row.values())
            if token not in seen:seen.add(token);records.append(row)
        if len(items)<500:break
    else:raise ValueError("Market snapshot exceeded regional record limit")
    if not records:raise ValueError("No valid published prices received")
    return records

def seed_if_empty(c,now):
    """On a fresh instance with no retrieved data, retain a dated real snapshot."""
    if c.execute("SELECT 1 FROM snapshots WHERE state!='__public__' AND fetched IS NOT NULL LIMIT 1").fetchone():return
    path=Path(__file__).resolve().parents[1]/"model_artifacts"/"market_snapshot_2026-12-28.json.gz"
    if not path.exists():return
    with gzip.open(path,"rt",encoding="utf-8") as f:seed=json.load(f)
    fetched=datetime.fromisoformat(seed["fetched_at"]).timestamp()
    for state,rows in seed["groups"].items():
        c.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?,?)",(state,now,fetched,json.dumps(rows,separators=(",",":")),"Official download unavailable; showing the dated, verified deployment snapshot (not live)."))

def refresh(state,now=None):
    now=time.time() if now is None else now
    key=os.getenv("DATA_GOV_IN_API_KEY","").strip()
    if not key:
        with LOCK:
            with db() as c:
                marker=c.execute("SELECT * FROM snapshots WHERE state='__public__'").fetchone()
                if marker and now-marker["checked"]<INTERVAL:return
            try:
                groups=public_download()
                with db() as c:
                    for name,rows in groups.items():
                        c.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?,?)",(name,now,now,json.dumps(rows,separators=(",",":")),None))
                    c.execute("UPDATE snapshots SET checked=?,error=? WHERE state!='__public__' AND checked<?",(now,"Region absent from latest published data; showing last verified snapshot.",now))
                    c.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?,?)",("__public__",now,now,"[]",None))
            except (OSError,ValueError,TypeError,KeyError,ET.ParseError):
                with db() as c:
                    c.execute("UPDATE snapshots SET checked=?,error=?",(now,"Official market download temporarily unavailable."))
                    seed_if_empty(c,now)
                    c.execute("INSERT INTO snapshots VALUES(?,?,?,?,?) ON CONFLICT(state) DO UPDATE SET checked=excluded.checked,error=excluded.error",("__public__",now,None,"[]","Official market download temporarily unavailable."))
        return
    with LOCK:
        with db() as c:
            prior=c.execute("SELECT * FROM snapshots WHERE state=?",(state,)).fetchone()
            if prior and now-prior["checked"]<INTERVAL:return
        try:
            rows=fetch_state(state,key)
            # Keep all rows in the returned daily snapshot; retain arrival date per record.
            with db() as c:c.execute("INSERT OR REPLACE INTO snapshots VALUES(?,?,?,?,?)",(state,now,now,json.dumps(rows,separators=(",",":")),None))
        except (OSError,ValueError,TypeError,KeyError):
            # Never expose URLs containing API key or overwrite previously verified prices.
            with db() as c:c.execute("INSERT INTO snapshots VALUES(?,?,?,?,?) ON CONFLICT(state) DO UPDATE SET checked=excluded.checked,error=excluded.error",(state,now,None,"[]","Market provider unavailable or returned no valid data."))

def snapshot(state):
    configured=True
    mode="registered_api_key" if os.getenv("DATA_GOV_IN_API_KEY","").strip() else "official_public_download"
    with db() as c:
        row=c.execute("SELECT * FROM snapshots WHERE state=?",(state,)).fetchone()
        marker=c.execute("SELECT * FROM snapshots WHERE state='__public__'").fetchone()
    iso=lambda value:datetime.fromtimestamp(value,timezone.utc).isoformat() if value else None
    records=json.loads(row["rows"]) if row else []
    return {"source":SOURCE,"source_url":PORTAL,"state":state,"states":states(),"configured":configured,"access_mode":mode,
        "status":("cached" if row and (row["error"] or time.time()-row["fetched"]>7200) else "available") if records else ("unavailable" if configured else "not_configured"),
        "last_checked_at":iso(row["checked"]) if row else None,"last_fetched_at":iso(row["fetched"]) if row else None,
        "next_check_at":iso(row["checked"]+INTERVAL) if row else None,"refresh_interval_seconds":INTERVAL,
        "publication_frequency":"daily","error":row["error"] if row else marker["error"] if marker else None,"records":records}
