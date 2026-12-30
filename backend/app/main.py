"""FastAPI application entry point for the Drone Security Analyst backend."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import (
    alerts,
    analyst,
    auth,
    dashboard,
    events,
    frames,
    monitoring,
    patrol,
    patrol_stream,
    telemetry,
    videos,
)
from app.core.config import settings
from app.database.init_db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # H4-1: refuse to start in production with an insecure/default secret key.
    if not settings.secret_key_is_safe:
        raise RuntimeError(
            "SECRET_KEY is not set (or is the insecure local default) while "
            "running in production mode. Set a strong SECRET_KEY before deploying."
        )
    init_db()
    # DATA-03 fix: reconcile stale active sessions. The telemetry simulator
    # runs in a process-local daemon thread; after a worker restart any
    # session still marked "running"/"paused" has no live simulator. Mark
    # them interrupted so the UI/dashboard do not show stale active state.
    _reconcile_stale_sessions()
    logger.info("Database initialized at %s", settings.database_url)
    logger.info("Vision provider: %s", settings.vision_provider)
    yield


def _reconcile_stale_sessions() -> None:
    """Mark sessions stuck in running/paused as interrupted (DATA-03).

    The telemetry simulator is process-local; on restart any session still
    in a running/paused state has no live simulator thread behind it.
    """
    from datetime import datetime, timezone

    from app.database.db import SessionLocal
    from app.database.models import MonitoringSession

    db = SessionLocal()
    try:
        from sqlalchemy import select

        stale = db.execute(
            select(MonitoringSession).where(
                MonitoringSession.status.in_(["running", "paused"])
            )
        ).scalars().all()
        now = datetime.now(timezone.utc)
        for sess in stale:
            sess.status = "interrupted"
            logger.warning(
                "Reconciled stale session %s (status=%s -> interrupted) on startup",
                sess.id,
                sess.status,
            )
        if stale:
            db.commit()
    except Exception:
        logger.exception("Session reconciliation failed")
    finally:
        db.close()


app = FastAPI(
    title="Drone Security Analyst Agent",
    description=(
        "AI-powered drone security monitoring: video analysis, frame indexing, "
        "event correlation, alert generation and an evidence-backed AI analyst."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
    # Do not leak internal error details to clients.
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error - please check the backend logs"},
    )


for router in (
    auth.router,
    dashboard.router,
    monitoring.router,
    patrol.router,
    patrol_stream.router,
    videos.router,
    frames.router,
    events.router,
    alerts.router,
    telemetry.router,
    analyst.router,
):
    app.include_router(router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "vision_provider": settings.vision_provider,
        "telemetry_simulated": True,
        "sim_label": settings.simulation_label,
        "thresholds": {
            "low_battery_pct": settings.low_battery_threshold_pct,
            "max_altitude_m": settings.max_drone_altitude_m,
        },
    }
