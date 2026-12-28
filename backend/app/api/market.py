from fastapi import APIRouter,HTTPException,Query
from app.services.market_prices import states,snapshot,refresh
router=APIRouter(prefix="/api/v1/market",tags=["farmer market"])
@router.get("/prices")
def prices(state:str|None=Query(default=None,max_length=80)):
    available=states()
    if not available:raise HTTPException(503,"Market regions are not configured.")
    state=state or available[0]
    if state not in available:raise HTTPException(422,"Choose a supported market state.")
    refresh(state)
    return snapshot(state)
