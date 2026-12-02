"""FastAPI application entry point for the Drone Security Analyst backend."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    alerts,
    analyst,
    auth,
    dashboard,
    events,
    frames,
    monitoring,
    telemetry,
    videos,
)
from app.core.config import settings
from app.database.init_db import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("Database initialized at %s", settings.database_url)
    logger.info("Vision provider: %s", settings.vision_provider)
    yield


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
        "sim_label": "All drone telemetry in this deployment is SIMULATED",
    }
