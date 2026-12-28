"""Multi-frame radar echo clustering and motion extrapolation.

Operates on georeferenced, time-aligned reflectivity samples, not raw radar
images. Echo clusters are NOT confirmed thunderstorms or warnings.
"""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from itertools import product
from math import radians, degrees, sin, cos, asin, atan2, sqrt, floor, hypot

EARTH_KM=6371.0
CLUSTER_RADIUS_KM=5.0
MAX_SPEED_KMH=100.0
MAX_GAP=timedelta(minutes=30)


def distance_coords(lat1,lon1,lat2,lon2):
    lat1,lat2=radians(lat1),radians(lat2)
    dlat=lat2-lat1;dlon=radians(lon2-lon1)
    return EARTH_KM*2*asin(min(1,sqrt(sin(dlat/2)**2+cos(lat1)*cos(lat2)*sin(dlon/2)**2)))


def distance(a,b):
    return distance_coords(a.latitude,a.longitude,b.latitude,b.longitude)


def xyz(lat,lon):
    lat,lon=radians(lat),radians(lon)
    return (EARTH_KM*cos(lat)*cos(lon),EARTH_KM*cos(lat)*sin(lon),EARTH_KM*sin(lat))


def centroid(points):
    x,y,z=[sum(v)/len(points) for v in zip(*(xyz(p.latitude,p.longitude) for p in points))]
    return [degrees(atan2(z,hypot(x,y))), degrees(atan2(y,x))]


def clusters(rows):
    """Single-linkage components using a spatial hash; deduplicate each grid point."""
    unique={}
    for r in rows:
        if r.reflectivity_dbz is None or r.reflectivity_dbz<40 or r.units.get("reflectivity_dbz","").casefold()!="dbz":
            continue
        key=(r.latitude,r.longitude)
        if key not in unique or unique[key].reflectivity_dbz<r.reflectivity_dbz:
            unique[key]=r
    points=[unique[k] for k in sorted(unique)]
    parents=list(range(len(points)))
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    bins=defaultdict(list)
    offsets=list(product((-1,0,1),repeat=3))
    for i,p in enumerate(points):
        cell=tuple(floor(v/CLUSTER_RADIUS_KM) for v in xyz(p.latitude,p.longitude))
        for dx,dy,dz in offsets:
            for j in bins.get((cell[0]+dx,cell[1]+dy,cell[2]+dz),()):
                if distance(p,points[j])<=CLUSTER_RADIUS_KM:
                    parents[root(i)]=root(j)
        bins[cell].append(i)
    groups=defaultdict(list)
    for i,p in enumerate(points):
        groups[root(i)].append(p)
    return [{"position":centroid(members),"dbz":max(r.reflectivity_dbz for r in members),
             "point_count":len(members)} for members in groups.values()]


def bearing(a,b):
    lat1,lat2=radians(a[0]),radians(b[0]);dlon=radians(b[1]-a[1])
    return (degrees(atan2(sin(dlon)*cos(lat2),cos(lat1)*sin(lat2)-sin(lat1)*cos(lat2)*cos(dlon)))+360)%360


def project(position, direction, distance_km):
    lat,lon=map(radians,position); angle=radians(direction); d=distance_km/EARTH_KM
    out_lat=asin(sin(lat)*cos(d)+cos(lat)*sin(d)*cos(angle))
    out_lon=lon+atan2(sin(angle)*sin(d)*cos(lat),cos(d)-sin(lat)*sin(out_lat))
    return [round(degrees(out_lat),6),round((degrees(out_lon)+540)%360-180,6)]


def associate(records, now=None):
    now=now or datetime.now(timezone.utc)
    sources=defaultdict(lambda:defaultdict(list))
    for r in records:
        if now-timedelta(minutes=90)<=r.timestamp<=now:
            sources[(r.source,r.product,r.station_id or "")][r.timestamp].append(r)
    output=[]
    for (source,product_name,station),frames in sorted(sources.items()):
        active=[]
        for stamp,rows in sorted(frames.items()):
            components=clusters(rows)
            # Link only adjacent frames from this exact radar stream. No
            # interpolation over a missing/clear frame or gap > 30 minutes.
            pairs=[]
            for i,track in enumerate(active):
                t,p=track[-1]
                gap=stamp-t
                if not timedelta(0)<gap<=MAX_GAP:
                    continue
                for j,c in enumerate(components):
                    d=distance_coords(*p["position"],*c["position"])
                    if d/(gap.total_seconds()/3600)<=MAX_SPEED_KMH:
                        pairs.append((d,i,j))
            used_left=set();used_right=set();next_tracks=[]
            for _,i,j in sorted(pairs):
                if i in used_left or j in used_right:
                    continue
                used_left.add(i);used_right.add(j)
                next_tracks.append(active[i]+[(stamp,components[j])])
            next_tracks.extend([[(stamp,c)] for j,c in enumerate(components) if j not in used_right])
            active=next_tracks
        for track in active:
            if len(track)<2:continue
            a,x=track[-2];b,y=track[-1]
            if now-b>timedelta(minutes=20):continue
            d=distance_coords(*x["position"],*y["position"])
            speed=d/((b-a).total_seconds()/3600)
            direction=bearing(x["position"],y["position"]) if d>0.05 else None
            projection=[{"minutes":m,"position":project(y["position"],direction,speed*m/60)}
                        for m in (15,30)] if direction is not None else []
            output.append({"from":x["position"],"to":y["position"],"from_time":a.isoformat(),"to_time":b.isoformat(),
                           "speed_kmh":round(speed,1),"bearing_deg":round(direction,1) if direction is not None else None,
                           "source":source,"product":product_name,"station_id":station or None,
                           "dbz":y["dbz"],"point_count":y["point_count"],"frames":len(track),
                           "history":[{"time":t.isoformat(),"position":c["position"],"dbz":c["dbz"],
                                       "point_count":c["point_count"]} for t,c in track],
                           "extrapolation":projection})
    return output
