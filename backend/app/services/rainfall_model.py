"""Location-specific, direct multi-horizon ridge rainfall model.

Train on hourly ERA5 reanalysis, evaluate chronologically, and persist only
plain JSON parameters. Recent model-derived precipitation is a proxy input;
this is not a gauge-validated or operational nowcast.
"""
import argparse
import hashlib
import json
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"
FEATURES = ["last_mm", "avg_3h_mm", "avg_6h_mm", "avg_24h_mm", "hour_sin", "hour_cos"]
HORIZONS = (1, 2, 3)
MODEL_PATH = Path(__file__).resolve().parents[1] / "model_artifacts" / "hyderabad_rainfall.json"


def fetch_json(endpoint, params):
    req = Request(endpoint + "?" + urlencode(params), headers={"Accept":"application/json","User-Agent":"KisanMitra-AI/0.2"})
    with urlopen(req, timeout=25) as response:
        raw = response.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Provider response too large.")
    return json.loads(raw)


def hourly_rows(payload):
    if payload.get("utc_offset_seconds") != 0 or payload.get("hourly_units", {}).get("precipitation") != "mm":
        raise ValueError("Expected hourly UTC precipitation in mm.")
    data = payload["hourly"]
    times, values = data["time"], data["precipitation"]
    if len(times) != len(values):
        raise ValueError("Unequal timestamp and precipitation arrays.")
    rows=[]
    for stamp,value in zip(times,values):
        t=datetime.fromisoformat(stamp.replace("Z","+00:00"))
        if t.tzinfo is None:
            t=t.replace(tzinfo=timezone.utc)
        if value is None or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
            raise ValueError("Missing or invalid hourly precipitation.")
        rows.append((t.astimezone(timezone.utc),float(value)))
    if any(b[0]-a[0]!=timedelta(hours=1) for a,b in zip(rows,rows[1:])):
        raise ValueError("Expected consecutive unique hourly timestamps.")
    return rows


def feature_vector(rows):
    if len(rows)<24:
        raise ValueError("24 consecutive recent hours are required.")
    recent=[v for _,v in rows[-24:]]
    hour=rows[-1][0].hour
    angle=2*math.pi*hour/24
    return [recent[-1],mean(recent[-3:]),mean(recent[-6:]),mean(recent),math.sin(angle),math.cos(angle)]


def solve(a,b):
    """Gaussian elimination with partial pivoting, small ridge system only."""
    matrix=[list(row)+[value] for row,value in zip(a,b)]
    n=len(b)
    for i in range(n):
        pivot=max(range(i,n),key=lambda j:abs(matrix[j][i]))
        matrix[i],matrix[pivot]=matrix[pivot],matrix[i]
        div=matrix[i][i]
        if abs(div)<1e-12:
            raise ValueError("Singular fit.")
        matrix[i]=[v/div for v in matrix[i]]
        for j in range(n):
            if j!=i:
                k=matrix[j][i]
                matrix[j]=[x-k*y for x,y in zip(matrix[j],matrix[i])]
    return [row[-1] for row in matrix]


def scale(x, means, scales):
    return [1.0]+[(v-m)/s for v,m,s in zip(x,means,scales)]


def predict_vector(model,h,x):
    weights=model["weights"][str(h)]
    return max(0.0,sum(a*b for a,b in zip(weights,scale(x,model["feature_means"],model["feature_scales"]))))


def metrics(actual,predicted):
    errors=[p-a for a,p in zip(actual,predicted)]
    hits=sum(a>=0.1 and p>=0.1 for a,p in zip(actual,predicted))
    misses=sum(a>=0.1 and p<0.1 for a,p in zip(actual,predicted))
    false=sum(a<0.1 and p>=0.1 for a,p in zip(actual,predicted))
    return {"mae_mm":round(mean(abs(e) for e in errors),6),
            "rmse_mm":round(math.sqrt(mean(e*e for e in errors)),6),
            "wet_hour_csi":round(hits/(hits+misses+false),6) if hits+misses+false else None,
            "wet_hours":hits+misses,"samples":len(actual)}


def train(payload, request_metadata, split_date):
    rows=hourly_rows(payload)
    if len(rows)<24*60:
        raise ValueError("At least 60 days of hourly history are required.")
    split=datetime.fromisoformat(split_date).replace(tzinfo=timezone.utc)
    # Only examples with all targets before the split are used for fitting.
    train_indices=[i for i in range(23,len(rows)-3) if rows[i+3][0]<split]
    test_indices=[i for i in range(23,len(rows)-3) if rows[i+1][0]>=split]
    if len(train_indices)<24*30 or len(test_indices)<24*14:
        raise ValueError("At least 30 training days and 14 held-out days required.")
    x=[feature_vector(rows[i-23:i+1]) for i in train_indices]
    means=[mean(col) for col in zip(*x)]
    scales=[math.sqrt(mean((v-m)**2 for v in col)) or 1.0 for col,m in zip(zip(*x),means)]
    z=[scale(v,means,scales) for v in x]
    cols=list(zip(*z))
    a=[[sum(u*v for u,v in zip(c,d)) + (10.0 if i==j and i>0 else 0.0)
        for j,d in enumerate(cols)] for i,c in enumerate(cols)]
    model={"version":1,"method":"direct multi-horizon ridge regression","features":FEATURES,
           "feature_means":means,"feature_scales":scales,"weights":{},
           "dataset":{"source":"Open-Meteo ERA5 reanalysis","request":request_metadata,
                      "grid_latitude":payload["latitude"],"grid_longitude":payload["longitude"],
                      "first_hour":rows[0][0].isoformat(),"last_hour":rows[-1][0].isoformat(),
                      "hourly_rows":len(rows),"sha256":hashlib.sha256(json.dumps(payload["hourly"],sort_keys=True,separators=(",",":")).encode()).hexdigest()},
           "train_samples":len(train_indices),"test_samples":len(test_indices),"test_start":split.isoformat(),
           "evaluation":{},"operationally_validated":False}
    tx=[feature_vector(rows[i-23:i+1]) for i in test_indices]
    for h in HORIZONS:
        target=[rows[i+h][1] for i in train_indices]
        model["weights"][str(h)]=solve(a,[sum(u*v for u,v in zip(c,target)) for c in cols])
        actual=[rows[i+h][1] for i in test_indices]
        fitted=[predict_vector(model,h,v) for v in tx]
        model["evaluation"][str(h)]={"ridge":metrics(actual,fitted),
            "persistence":metrics(actual,[v[0] for v in tx]),
            "climatology":metrics(actual,[mean(target)]*len(actual))}
    return model


def load_model(path=None):
    with Path(path or os.getenv("RAINFALL_MODEL_PATH",str(MODEL_PATH))).open(encoding="utf-8") as f:
        model=json.load(f)
    if model["version"]!=1 or model["features"]!=FEATURES:
        raise ValueError("Unsupported model artifact.")
    for h in HORIZONS:
        if len(model["weights"][str(h)])!=len(FEATURES)+1:
            raise ValueError("Incorrect model dimensions.")
    if len(model["feature_means"])!=len(FEATURES) or len(model["feature_scales"])!=len(FEATURES):
        raise ValueError("Incorrect feature dimensions.")
    vectors=[model["feature_means"],model["feature_scales"]]+[model["weights"][str(h)] for h in HORIZONS]
    if any(not math.isfinite(v) for vec in vectors for v in vec) or any(v<=0 for v in model["feature_scales"]):
        raise ValueError("Invalid model parameters.")
    return model


class CoverageError(ValueError):
    pass


def nowcast(lat,lon,model,now=None,fetch=fetch_json):
    now=now or datetime.now(timezone.utc)
    ds=model["dataset"]
    # Constrain use to the training grid's immediate region (not arbitrary farms).
    from app.services.storms import distance_coords
    if distance_coords(lat,lon,ds["grid_latitude"],ds["grid_longitude"])>25:
        raise CoverageError("This research model covers only locations within 25 km of its Hyderabad-area training grid.")
    # Query the training grid rather than pretending to have farm-scale resolution.
    payload=fetch(FORECAST,{"latitude":ds["grid_latitude"],"longitude":ds["grid_longitude"],
                         "hourly":"precipitation","past_days":2,"forecast_days":1,"timezone":"GMT"})
    rows=[r for r in hourly_rows(payload) if r[0]<=now.replace(minute=0,second=0,microsecond=0)]
    if not rows or now-rows[-1][0]>timedelta(hours=2):
        raise ValueError("Recent model precipitation is unavailable or stale.")
    x=feature_vector(rows)
    result=[]
    for h in HORIZONS:
        t=rows[-1][0]+timedelta(hours=h)
        if t>now:
            result.append({"valid_at":t.isoformat(),"horizon_hours":h,"precipitation_mm":round(predict_vector(model,h,x),3),"persistence_mm":round(x[0],3)})
    return {"input_as_of":rows[-1][0].isoformat(),"input_source":"Open-Meteo recent model estimates (not rain gauges)",
            "forecast":result,"model":model["method"],"operationally_validated":False,
            "notice":"Research forecast only; independently observed rainfall has not validated the model. Do not use as an official warning."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--latitude",type=float,default=17.4);p.add_argument("--longitude",type=float,default=78.5)
    p.add_argument("--start",default="2023-01-01");p.add_argument("--end",default="2025-12-31")
    p.add_argument("--split",default="2025-01-01")
    p.add_argument("--output",default=str(MODEL_PATH));p.add_argument("--input-json")
    args=p.parse_args()
    params={"latitude":args.latitude,"longitude":args.longitude,"start_date":args.start,"end_date":args.end,"hourly":"precipitation","timezone":"GMT","models":"era5"}
    payload=json.loads(Path(args.input_json).read_text()) if args.input_json else fetch_json(ARCHIVE,params)
    model=train(payload,params,args.split)
    target=Path(args.output)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(model,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"dataset":model["dataset"],"train_samples":model["train_samples"],"test_samples":model["test_samples"],"evaluation":model["evaluation"]},indent=2))
if __name__=="__main__":
    main()
