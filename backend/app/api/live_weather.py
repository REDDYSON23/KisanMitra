"""Location-aware radar playback and curated real storm tracks."""
from fastapi import APIRouter, HTTPException, Query
from app.services.live_weather import radar, storms
import logging

router=APIRouter(prefix="/api/v1/weather-live",tags=["live weather"])
logger=logging.getLogger(__name__)

@router.get("/radar")
def local_radar(latitude:float=Query(ge=-85,le=85),longitude:float=Query(ge=-180,le=180)):
    try:return radar(latitude,longitude)
    except (OSError,ValueError,TypeError,KeyError):
        logger.warning("Public radar imagery temporarily unavailable")
        raise HTTPException(503,"Radar imagery unavailable from RainViewer. Check official IMD radar.")

@router.get("/storms")
def storm_catalog():
    try:return storms()
    except (OSError,ValueError,TypeError,KeyError):
        logger.warning("NASA EONET event catalog temporarily unavailable")
        raise HTTPException(503,"The NASA storm catalog could not be refreshed. No replacement events generated.")
