"""Reproducible IEM archive motion check; future radar is a proxy, not truth labels."""
import argparse
from pathlib import Path
import time
import hashlib
import json
from datetime import datetime, timedelta, timezone
from statistics import mean
from app.providers.iem_radar import WORLD, get_bytes, archive_url, decode_frame
from app.schemas.observations import RadarObservation
from app.services.storms import associate, clusters, distance_coords, project

def evaluate(frames):
    """Associate forecasts to future clusters via initial-position nearest matching.
    Report unmatched cases; no claim of true cell identity.
    """
    report={}
    for lead in (15,30):
        errors=[]; persistence=[]; total=0
        for t,rows in sorted(frames.items()):
            future=frames.get(t+timedelta(minutes=lead))
            if future is None:continue
            observations=[r for k,v in frames.items() if t-timedelta(minutes=90)<=k<=t for r in v]
            tracks=associate(observations,t)
            targets=clusters(future)
            total+=len(tracks)
            pairs=[]
            for i,track in enumerate(tracks):
                for j,target in enumerate(targets):
                    d=distance_coords(*track["to"],*target["position"])
                    if d<=100*lead/60:
                        pairs.append((d,i,j))
            seen_i=set();seen_j=set()
            for d,i,j in sorted(pairs):
                if i in seen_i or j in seen_j:continue
                seen_i.add(i);seen_j.add(j)
                tr=tracks[i]
                projected=project(tr["to"],tr["bearing_deg"],tr["speed_kmh"]*lead/60) if tr["bearing_deg"] is not None else tr["to"]
                errors.append(distance_coords(*projected,*targets[j]["position"]))
                persistence.append(d)
        report[str(lead)]={"candidate_tracks":total,"matched":len(errors),"unmatched":total-len(errors),
            "mean_centroid_error_km":round(mean(errors),3) if errors else None,
            "stationary_mean_centroid_error_km":round(mean(persistence),3) if persistence else None}
    return report

def run(start,count,bounds,cache_dir=None):
    if not 7<=count<=25 or start.minute%5 or start.second or start.microsecond:
        raise ValueError("Choose 7–25 five-minute frames and an aligned UTC start")
    world=get_bytes(WORLD,1000)
    frames={}; provenance=[]
    slots=[start+timedelta(minutes=5*i) for i in range(count)]
    urls=[archive_url(t) for t in slots]
    cache=Path(cache_dir) if cache_dir else None
    if cache:cache.mkdir(parents=True,exist_ok=True)
    for t,url in zip(slots,urls):
        path=cache/url.rsplit("/",1)[-1] if cache else None
        if path and path.exists():
            data=path.read_bytes()
        else:
            data=get_bytes(url)
            if path:path.write_bytes(data)
            time.sleep(1)
        stamp,rows=decode_frame(data,world,bounds,t)
        # Align only archive slot keys for scoring; retain actual timestamp in provenance.
        frames[t]=[RadarObservation.model_validate({**r,"timestamp":t}) for r in rows]
        provenance.append({"slot":t.isoformat(),"generation_time":stamp.isoformat(),"url":url,"sha256":hashlib.sha256(data).hexdigest(),
                           "samples":len(rows),"strong_echo_samples":sum((r["reflectivity_dbz"] or -99)>=40 for r in rows)})
    return {"source":"Iowa Environmental Mesonet NEXRAD N0R, United States only","bounds":bounds,
            "world_file":WORLD,"world_sha256":hashlib.sha256(world).hexdigest(),"frames":provenance,"evaluation":evaluate(frames),
            "operationally_validated":False,"notice":"Research comparison against later mosaic centroids; approximate matches, fixed selected case, not independent cell labels or Indian validation."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start",default="2025-05-16T22:00:00+00:00")
    p.add_argument("--count",type=int,default=10)
    p.add_argument("--bounds",type=float,nargs=4,default=(38.8,40.0,-88.4,-87.2))
    p.add_argument("--cache-dir",help="Optional local directory for immutable archived PNGs")
    args=p.parse_args()
    t=datetime.fromisoformat(args.start)
    if t.tzinfo is None: p.error("UTC timezone required")
    print(json.dumps(run(t.astimezone(timezone.utc),args.count,args.bounds,args.cache_dir),indent=2))
