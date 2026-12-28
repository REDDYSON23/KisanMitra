"""Account, farm, forecast and personal report endpoints. No fake live data."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, ConfigDict
from app.services.farm_weather import forecast, planning
from app.providers.base import ProviderConnectionError, ProviderNotConfigured

router = APIRouter(prefix="/api/v1/farm", tags=["farmer workspace"])
bearer = HTTPBearer(auto_error=False)
Crop = Literal["paddy", "maize", "wheat", "jowar", "bajra", "ragi", "millets", "cotton", "sugarcane", "groundnut", "soybean", "sesame", "sunflower", "mustard", "castor", "redgram", "bengalgram", "blackgram", "greengram", "cowpea", "chilli", "turmeric", "ginger", "coriander", "tomato", "onion", "potato", "brinjal", "okra", "cabbage", "cauliflower", "gourds", "leafy", "banana", "mango", "citrus", "coconut", "watermelon", "other"]

@contextmanager
def db():
    path = Path(os.getenv("FARM_DB_PATH", "./data/farms.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS farms(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, name TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, crop TEXT NOT NULL, location_label TEXT NOT NULL DEFAULT '', crop_stage TEXT NOT NULL DEFAULT 'unknown', area_acres REAL);
        CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, description TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, farm_id INTEGER NOT NULL REFERENCES farms(id) ON DELETE CASCADE, kind TEXT NOT NULL, valid_day TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(farm_id,kind,valid_day));
        CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY, count INTEGER NOT NULL, expires INTEGER NOT NULL);
        """)
        columns={r["name"] for r in conn.execute("PRAGMA table_info(farms)")}
        for name,definition in (("location_label","TEXT NOT NULL DEFAULT ''"),("crop_stage","TEXT NOT NULL DEFAULT 'unknown'"),("area_acres","REAL")):
            if name not in columns:
                try:conn.execute(f"ALTER TABLE farms ADD COLUMN {name} {definition}")
                except sqlite3.OperationalError:
                    if name not in {r["name"] for r in conn.execute("PRAGMA table_info(farms)")}:raise
        conn.commit()
        yield conn
        conn.commit()
    finally:
        conn.close()

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ":" + digest

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def attempt(key,limit=10):
    now = int(time.time())
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM attempts WHERE expires <= ?", (now,))
        row = c.execute("SELECT count FROM attempts WHERE key=?", (key,)).fetchone()
        if row and row["count"] >= limit:
            raise HTTPException(429, "Too many attempts; try again in 15 minutes.")
        c.execute("INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1", (key, now+900))

def user(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth:
        raise HTTPException(401, "Sign in first.")
    with db() as c:
        row = c.execute("SELECT users.id, users.email FROM users JOIN sessions ON users.id=sessions.user_id WHERE token=? AND expires>?",
                        (token_hash(auth.credentials), int(time.time()))).fetchone()
        if not row:
            raise HTTPException(401, "Session expired; sign in again.")
        return dict(row)

class Credentials(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10, max_length=128)

class Point(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    crop: Crop = "paddy"

class Farm(Point):
    name: str = Field(min_length=1, max_length=100)
    location_label: str = Field(default="",max_length=200)
    crop_stage: Literal["unknown","seedling","vegetative","flowering","harvest"] = "unknown"
    area_acres: float | None = Field(default=None,gt=0,le=100000)


class Report(BaseModel):
    description: str = Field(min_length=3, max_length=1000)

def session(c, uid):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token), uid, int(time.time())+86400))
    return {"token": token, "expires_in": 86400}

@router.post("/register", status_code=201)
def register(data: Credentials, request: Request):
    attempt("register:" + (request.client.host if request.client else "unknown"))
    try:
        with db() as c:
            cur = c.execute("INSERT INTO users(email,password) VALUES(?,?)", (data.email.lower(), password_hash(data.password)))
            return session(c, cur.lastrowid)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Account already exists.")

@router.post("/login")
def login(data: Credentials, request: Request):
    attempt("login:" + (request.client.host if request.client else "unknown"))
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (data.email.lower(),)).fetchone()
        salt = row["password"].split(":")[0] if row else "0"*32
        valid = password_hash(data.password, salt)
        if not row or not hmac.compare_digest(valid, row["password"]):
            raise HTTPException(401, "Invalid credentials.")
        return session(c, row["id"])

@router.post("/logout", status_code=204)
def logout(auth: HTTPAuthorizationCredentials = Depends(bearer), account=Depends(user)):
    with db() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (token_hash(auth.credentials),))
    return Response(status_code=204)

@router.get("/me")
def me(account=Depends(user)):
    return account

@router.get("/farms")
def farms(account=Depends(user)):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,name,latitude,longitude,crop,location_label,crop_stage,area_acres FROM farms WHERE user_id=? ORDER BY id", (account["id"],))]

@router.post("/farms", status_code=201)
def add_farm(data: Farm, account=Depends(user)):
    with db() as c:
        if c.execute("SELECT count(*) FROM farms WHERE user_id=?", (account["id"],)).fetchone()[0] >= 30:
            raise HTTPException(409, "Farm limit reached.")
        cur = c.execute("INSERT INTO farms(user_id,name,latitude,longitude,crop,location_label,crop_stage,area_acres) VALUES(?,?,?,?,?,?,?,?)", (account["id"],data.name,data.latitude,data.longitude,data.crop,data.location_label,data.crop_stage,data.area_acres))
        return {"id":cur.lastrowid, **data.model_dump()}

@router.put("/farms/{farm_id}")
def update_farm(farm_id:int,data:Farm,account=Depends(user)):
    with db() as c:
        if not c.execute("UPDATE farms SET name=?,latitude=?,longitude=?,crop=?,location_label=?,crop_stage=?,area_acres=? WHERE id=? AND user_id=?",
            (data.name,data.latitude,data.longitude,data.crop,data.location_label,data.crop_stage,data.area_acres,farm_id,account["id"])).rowcount:
            raise HTTPException(404,"Farm not found.")
    return {"id":farm_id,**data.model_dump()}

@router.delete("/farms/{farm_id}", status_code=204)
def delete_farm(farm_id:int, account=Depends(user)):
    with db() as c:
        if not c.execute("DELETE FROM farms WHERE id=? AND user_id=?", (farm_id,account["id"])).rowcount:
            raise HTTPException(404, "Farm not found.")
    return Response(status_code=204)

def forecast_response(data):
    try:
        rows = forecast(data.latitude, data.longitude)
    except (ProviderConnectionError, ProviderNotConfigured, ValueError, TypeError):
        raise HTTPException(503, "Weather provider unavailable. No forecast substituted.")
    if not rows:
        raise HTTPException(503, "No usable future forecast received.")
    return {"source":rows[0].get("source","Provider model forecast"), "kind":"provider_model_forecast", "issued_at":datetime.now(timezone.utc).isoformat(),
            "source_retrieved_at":rows[0].get("provider_retrieved_at"), "data_status":rows[0].get("provider_cache_status") or "available", "rows": rows, "planning": planning(rows,data.crop), "notice":"Experimental planning thresholds; not official warnings or validated agronomic advice."}

@router.post("/forecast")
def point_forecast(data: Point, request: Request):
    attempt("forecast:" + (request.client.host if request.client else "unknown"), limit=60)
    return forecast_response(data)

@router.post("/farms/{farm_id}/check")
def check_farm(farm_id:int, account=Depends(user)):
    attempt("check:" + str(account["id"]))
    with db() as c:
        row=c.execute("SELECT * FROM farms WHERE id=? AND user_id=?", (farm_id,account["id"])).fetchone()
    if not row:
        raise HTTPException(404, "Farm not found.")
    result=forecast_response(Point(**dict(row)))
    with db() as c:
        for kind in (result["planning"]["flags"] if result["data_status"]!="stale_fallback" else []):
            stamp=result["issued_at"]
            c.execute("INSERT OR IGNORE INTO alerts(user_id,farm_id,kind,valid_day,created_at) VALUES(?,?,?,?,?)", (account["id"],farm_id,kind,stamp[:10],stamp))
    return result

@router.get("/alerts")
def alerts(account=Depends(user)):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT alerts.id,farms.name,kind,created_at FROM alerts JOIN farms ON farms.id=alerts.farm_id WHERE alerts.user_id=? ORDER BY alerts.id DESC LIMIT 100", (account["id"],))]

@router.get("/reports")
def reports(account=Depends(user)):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,description,created_at FROM reports WHERE user_id=? ORDER BY id DESC LIMIT 100", (account["id"],))]

@router.post("/reports", status_code=201)
def add_report(data: Report, account=Depends(user)):
    with db() as c:
        if c.execute("SELECT count(*) FROM reports WHERE user_id=?", (account["id"],)).fetchone()[0] >= 1000:
            raise HTTPException(409, "Report limit reached.")
        cur=c.execute("INSERT INTO reports(user_id,description,created_at) VALUES(?,?,?)", (account["id"],data.description,datetime.now(timezone.utc).isoformat()))
        return {"id":cur.lastrowid}
