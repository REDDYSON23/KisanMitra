"""Experimental radar echo point association; not a storm-cell detector or warning."""
from datetime import datetime, timezone, timedelta
from math import radians, sin, cos, asin, sqrt

def distance(a,b):
    lat1,lat2=radians(a.latitude),radians(b.latitude)
    dlat=lat2-lat1;dlon=radians(b.longitude-a.longitude)
    return 6371*2*asin(min(1,sqrt(sin(dlat/2)**2+cos(lat1)*cos(lat2)*sin(dlon/2)**2)))

def associate(records, now=None):
    now=now or datetime.now(timezone.utc)
    rows=[r for r in records if r.reflectivity_dbz is not None and r.reflectivity_dbz>=40 and now-timedelta(minutes=60)<=r.timestamp<=now]
    times=sorted({r.timestamp for r in rows})
    if len(times)<2:
        return []
    a,b=times[-2:];delta=(b-a).total_seconds()/3600
    if delta>0.5:
        return []
    left=[r for r in rows if r.timestamp==a];right=[r for r in rows if r.timestamp==b]
    pairs=sorted((distance(x,y),i,j) for i,x in enumerate(left) for j,y in enumerate(right) if x.source==y.source and x.product==y.product and x.station_id==y.station_id)
    used1,used2=set(),set();out=[]
    for d,i,j in pairs:
        if i in used1 or j in used2 or d/delta>100:continue
        x,y=left[i],right[j];used1.add(i);used2.add(j)
        out.append({"from":[x.latitude,x.longitude],"to":[y.latitude,y.longitude],"from_time":a.isoformat(),"to_time":b.isoformat(),"speed_kmh":round(d/delta,1),"source":y.source,"dbz":y.reflectivity_dbz})
    return out
