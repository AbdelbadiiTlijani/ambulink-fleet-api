import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app import db
from app.metrics import DB_UP

logger = logging.getLogger("ambulink.health")

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness: the process is running")
def live() -> dict[str, str]:
    
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness: the API can serve traffic (PostgreSQL reachable)",
    responses={503: {"description": "Database unreachable"}},
)
def ready() -> JSONResponse:
    try:
        db.check_database()
    except Exception:
        DB_UP.set(0)
        logger.warning("readiness_failed", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "checks": {"database": "down"}},
        )
    DB_UP.set(1)
    return JSONResponse(content={"status": "ready", "checks": {"database": "up"}})
