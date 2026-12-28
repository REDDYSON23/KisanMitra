"""Read-only research model endpoints."""
import logging
from fastapi import APIRouter, HTTPException, Query, Request
from app.api.farms import attempt
from app.services.rainfall_model import CoverageError, load_model, nowcast

router=APIRouter(prefix="/api/v1/rainfall",tags=["rainfall research"])
logger=logging.getLogger(__name__)


def artifact():
    try:
        return load_model()
    except (OSError,ValueError,KeyError,TypeError):
        logger.exception("Rainfall model artifact unavailable")
        raise HTTPException(503,"Rainfall research model is unavailable.")


@router.get("/model")
def model_info():
    model=artifact()
    return {k:model[k] for k in ("method","dataset","train_samples","test_samples","test_start","evaluation","operationally_validated")}


@router.get("/nowcast")
def predict(request:Request,latitude:float=Query(ge=-90,le=90),longitude:float=Query(ge=-180,le=180)):
    attempt("rainfall:"+(request.client.host if request.client else "unknown"))
    model=artifact()
    try:
        return nowcast(latitude,longitude,model)
    except CoverageError as exc:
        # The requested location is outside the model scope.
        raise HTTPException(422,str(exc)) from exc
    except (OSError,ValueError,KeyError,TypeError):
        logger.exception("Recent model inputs unavailable")
        raise HTTPException(503,"Rainfall input provider unavailable.") from None
