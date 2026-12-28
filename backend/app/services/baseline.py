"""Reproducible, chronological evaluation of a rainfall persistence baseline.
Input CSV: timestamp,rain_mm (one location, regular hourly observations).
This is deliberately not an operational weather model.
"""
import argparse
import csv
import json
import math
from datetime import datetime, timedelta

def evaluate(rows):
    rows = sorted(rows)
    if len(rows) < 24:
        raise ValueError("At least 24 hourly observations are required.")
    if any(not math.isfinite(v) or v < 0 or t.tzinfo is None for t,v in rows):
        raise ValueError("Rainfall must be finite, nonnegative and timestamps timezone-aware.")
    if any(b[0]-a[0] != timedelta(hours=1) for a,b in zip(rows,rows[1:])):
        raise ValueError("Records must be unique and consecutive hourly observations.")
    split = int(len(rows)*0.8)
    train, test = rows[:split], rows[split:]
    # Fit an unconditional mean on the training period only.
    mean = sum(v for _,v in train)/len(train)
    x=[v for _,v in train[:-1]]
    y=[v for _,v in train[1:]]
    mx,my=sum(x)/len(x),sum(y)/len(y)
    variance=sum((v-mx)**2 for v in x)
    slope=sum((a-mx)*(b-my) for a,b in zip(x,y))/variance if variance else 0.0
    intercept=my-slope*mx
    predictions = [rows[i-1][1] for i in range(split,len(rows))]
    fitted=[max(0.0,intercept+slope*p) for p in predictions]
    actual = [v for _,v in test]
    return {"train_count":len(train),"test_count":len(test),"test_start":test[0][0].isoformat(),
            "persistence_mae_mm":sum(abs(a-p) for a,p in zip(actual,predictions))/len(actual),
            "train_mean_mae_mm":sum(abs(a-mean) for a in actual)/len(actual),
            "lag_regression_mae_mm":sum(abs(a-p) for a,p in zip(actual,fitted))/len(actual),
            "lag_regression":{"intercept":intercept,"slope":slope},
            "method":"one-hour rolling persistence, training climatology and fitted autoregression",
            "operationally_validated":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("csv");args=p.parse_args()
    with open(args.csv, newline="", encoding="utf-8") as f:
        rows=[(datetime.fromisoformat(r["timestamp"].replace("Z","+00:00")),float(r["rain_mm"])) for r in csv.DictReader(f)]
    print(json.dumps(evaluate(rows),indent=2))
if __name__=="__main__":
    main()
