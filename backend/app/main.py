"""KisanMitra API starter. The bundled response is explicitly demo data."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from app.api.routes import ingest_and_store, ingestion, registry, repository, router as data_router

logger = logging.getLogger(__name__)


async def scheduled_ingestion():
    fallback = max(30, _env_int("INGEST_INTERVAL_SECONDS", 900))
    last_attempt: dict[str, float] = {}
    failures: dict[str, int] = {}
    while True:
        now = asyncio.get_running_loop().time()
        due_in = []
        for source_type in registry.configured_source_types():
            provider = registry.get(source_type)
            configured = max(30, _env_int(f"INGEST_{source_type.upper()}_INTERVAL_SECONDS", fallback))
            published = provider.metadata.update_interval_seconds or 30
            interval = max(configured, published)
            retry_interval = min(6, 2 ** failures.get(source_type, 0)) * interval
            due_at = last_attempt.get(source_type, 0) + retry_interval
            due_in.append(max(0, due_at - now))
            if due_at > now:
                continue
            last_attempt[source_type] = now
            try:
                coordinates = {}
                if getattr(provider, "latitude", None) is not None and getattr(provider, "longitude", None) is not None:
                    coordinates = {"latitude": provider.latitude, "longitude": provider.longitude}
                result = await asyncio.to_thread(ingest_and_store, source_type, **coordinates)
                if result.get("mode") == "live":
                    failures[source_type] = 0
                else:
                    failures[source_type] = min(3, failures.get(source_type, 0) + 1)
                    logger.warning("Scheduled ingestion for %s did not produce validated observations: %s",
                                   source_type, result.get("provider_status", {}).error_information if hasattr(result.get("provider_status"), "error_information") else "provider unavailable")
            except Exception:
                failures[source_type] = min(3, failures.get(source_type, 0) + 1)
                logger.exception("Scheduled ingestion failed for %s", source_type)
        now = asyncio.get_running_loop().time()
        sleep_for = min((max(1, delay) for delay in due_in if delay > 0), default=30)
        await asyncio.sleep(min(60, sleep_for))


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        logger.warning("Invalid %s; using %s", name, default)
        return default


async def scheduled_market():
    from app.services.market_prices import refresh,configured_states
    while True:
        for state in configured_states():
            try:await asyncio.to_thread(refresh,state)
            except Exception:logger.warning("Market snapshot check failed.")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        repository.initialize()
    except Exception as exc:
        repository.database.mark_unavailable(exc)
    task = asyncio.create_task(scheduled_ingestion(), name="kisanmitra-ingestion")
    market_task = asyncio.create_task(scheduled_market(), name="kisanmitra-market")
    try:
        yield
    finally:
        for worker in (task,market_task):worker.cancel()
        await asyncio.gather(task,market_task,return_exceptions=True)

app = FastAPI(title="KisanMitra AI API", version="0.1.0", description="Provider weather forecasts, experimental analysis, and farmer planning. Not official warnings.", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.include_router(data_router)
from app.api.farms import router as farm_router, Point, forecast_response, attempt
app.include_router(farm_router)
from app.api.rainfall import router as rainfall_router
app.include_router(rainfall_router)
from app.api.locations import router as locations_router
from app.api.market import router as market_router
app.include_router(locations_router)
app.include_router(market_router)
from app.api.live_weather import router as live_weather_router
app.include_router(live_weather_router)

@app.get("/", include_in_schema=False, response_class=HTMLResponse)
def root():
    """Show a browser-friendly landing page for the API service."""
    static_index = Path(os.getenv("FRONTEND_DIST", "dist")) / "index.html"
    if static_index.is_file():
        return FileResponse(static_index)
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b3e70">
  <title>KisanMitra AI · Service</title>
  <style>
    *{box-sizing:border-box}body{margin:0;min-height:100vh;background:linear-gradient(145deg,#edf5fc,#f7fafc 58%,#edf7ef);color:#173451;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;display:grid;place-items:center;padding:24px}.panel{width:min(680px,100%);background:#fff;border:1px solid #dce7f0;border-radius:20px;padding:clamp(24px,6vw,48px);box-shadow:0 20px 60px #143d6114}.brand{display:flex;align-items:center;gap:12px}.mark{width:48px;height:48px;display:grid;place-items:center;background:#e8f5e9;color:#23804b;border-radius:14px;font-size:27px}.brand strong{font-size:20px;color:#123e68}.brand small{display:block;color:#70849a;font-size:12px}.badge{display:inline-flex;align-items:center;gap:7px;margin-top:30px;border:1px solid #f0dcac;background:#fff8e8;color:#92691f;border-radius:30px;padding:5px 11px;font-size:12px;font-weight:700}.dot{width:7px;height:7px;border-radius:50%;background:#dfa333}h1{font-size:clamp(27px,5vw,38px);line-height:1.15;letter-spacing:-1px;margin:12px 0;color:#153c60}p{color:#63788d;margin:0 0 23px}.links{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:11px}.links a{min-height:78px;padding:15px;border:1px solid #dfe8f0;border-radius:12px;text-decoration:none;color:#174b7a;display:flex;flex-direction:column;justify-content:center;font-weight:700;transition:.15s}.links a:hover{border-color:#80b6e9;background:#f5faff;transform:translateY(-1px)}.links a span{font-size:12px;color:#7a8da1;font-weight:400;margin-top:2px}.note{font-size:12px;margin:22px 0 0;padding-top:17px;border-top:1px solid #edf1f4;color:#8090a0}@media(max-width:480px){body{padding:14px}.panel{border-radius:16px}.links{grid-template-columns:1fr}.links a{min-height:65px}}
  </style>
</head>
<body>
  <main class="panel">
    <div class="brand"><div class="mark" aria-hidden="true">🌱</div><div><strong>KisanMitra AI</strong><small>Weather Ready Farmers, Stronger Tomorrow</small></div></div>
    <div class="badge"><i class="dot"></i> API SERVICE · DEMO MODE</div>
    <h1>Backend is running</h1>
    <p>This API is ready for development. Weather providers and a validated nowcasting model are not configured, so no live weather or AI predictions are served.</p>
    <nav class="links" aria-label="Service links">
      <a href="http://127.0.0.1:5173/">Open dashboard<span>Frontend development server</span></a>
      <a href="/docs">API documentation<span>Explore and call endpoints</span></a>
      <a href="/health">Health check<span>Service status and timestamp</span></a>
      <a href="/api/v1/status">Data source status<span>Provider and model configuration</span></a>
    </nav>
    <p class="note">Sample fixtures are demonstrations only. Do not use them for operational weather or farm safety decisions.</p>
  </main>
</body>
</html>"""

class Location(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    name: str = "Hyderabad, Telangana"

@app.get("/health")
@app.get("/api/v1/health")
def health():
    database_ok, database_error = repository.health()
    return {
        "status": "ok",
        "mode": "demo",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": "available" if database_ok else "unavailable",
        "database_error": database_error,
    }

@app.get("/api/v1/status")
def status():
    source_statuses = ingestion.all_source_statuses()
    return {
        "mode": "live" if any(source.connection_status in {"live", "connected"} for source in source_statuses) else "demo",
        "sources": {source.source_type: source.connection_status for source in source_statuses},
        "model": "not_loaded",
    }

@app.post("/api/v1/nowcast")
def nowcast(location: Location, request: Request):
    attempt("forecast:" + (request.client.host if request.client else "unknown"))
    result = forecast_response(Point(latitude=location.latitude, longitude=location.longitude))
    cutoff = datetime.now(timezone.utc).timestamp() + 180*60
    result["rows"] = [r for r in result["rows"] if datetime.fromisoformat(r["forecast_valid_time"]).timestamp() <= cutoff]
    from app.services.farm_weather import planning
    result["planning"] = planning(result["rows"], "paddy")
    return {**result, "mode": "provider_forecast", "is_live": False, "model": None,
            "location": location.model_dump(), "horizon_minutes": 180,
            "message": "Provider model forecast, not an independently trained or validated nowcast."}

@app.get("/api/v1/advisories")
def advisories(crop: Literal["paddy", "cotton", "maize", "chilli"] = "paddy"):
    return {"mode": "demo", "crop": crop, "items": [{"type": "example", "text": "Check drainage in low-lying fields before expected rain.", "verified": False}]}

# Render / Docker: serve the built SPA from the same origin as the API.
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
frontend = Path(os.getenv("FRONTEND_DIST", "dist"))
if (frontend / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")
    @app.get("/{page}", include_in_schema=False)
    def spa(page: str):
        from fastapi import HTTPException
        if page not in {"map","radar","satellite","lightning","nwp","nowcast","storms","forecast","advisory","crops","irrigation","markets","livestock","alerts","community","analysis","sources","reports","settings"}:
            raise HTTPException(404, "Page not found.")
        return FileResponse(frontend / "index.html")
