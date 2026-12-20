import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.db import Base, engine
from app.logging_config import setup_logging
from app.metrics import HTTP_IN_PROGRESS, HTTP_LATENCY, HTTP_REQUESTS
from app.routes import ambulances, health

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger("ambulink")

QUIET_ROUTES = {"/metrics", "/health/live", "/health/ready"}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Initialisation de la base (Alembic prévu en production)
    Base.metadata.create_all(engine)
    logger.info("startup_complete")
    yield
    engine.dispose()
    logger.info("shutdown_complete")


app = FastAPI(
    title="AmbuLink Fleet API",
    version="1.0.0",
    description=(
        "Fictional ambulance fleet tracking: registration, GPS position updates, "
        "status, health probes and Prometheus metrics. No personal or medical data."
    ),
    lifespan=lifespan,
)
app.include_router(ambulances.router)
app.include_router(health.router)


@app.middleware("http")
async def observe_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Request id, structured access log and RED metrics for every request."""
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    start = time.perf_counter()
    status_code = 500
    HTTP_IN_PROGRESS.inc()
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["x-request-id"] = request_id
        return response
    finally:
        HTTP_IN_PROGRESS.dec()
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        HTTP_REQUESTS.labels(request.method, route_path, str(status_code)).inc()
        HTTP_LATENCY.labels(request.method, route_path).observe(elapsed)
        logger.log(
            logging.DEBUG if route_path in QUIET_ROUTES else logging.INFO,
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "route": route_path,
                "path": request.url.path,
                "status": status_code,
                "duration_ms": round(elapsed * 1000, 2),
            },
        )


@app.exception_handler(OperationalError)
async def database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
    logger.error("database_unavailable", extra={"error": str(exc.orig)})
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
