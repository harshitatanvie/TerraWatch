import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, analytics, auth, change_detection, detection, encroachment, imagery, parcels, reports
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.rate_limit import InMemoryRateLimiter
from app.database.base import Base
from app.database.session import engine
from app.middleware.logging_mw import RequestLoggingMiddleware
import app.models  # noqa: F401

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

settings = get_settings()

app = FastAPI(
    title="TerraWatch API",
    description=(
        "AI-Powered Government Land Encroachment Detection and Monitoring Platform. "
        "NOTE: Automated detections and spatial overlaps are indicators requiring human "
        "verification and official ownership review — never legal proof."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(InMemoryRateLimiter)

# Ensure tables exist for local dev startup (Alembic handles production/PostGIS migrations)
Base.metadata.create_all(bind=engine)

prefix = settings.API_PREFIX
app.include_router(admin.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(parcels.router, prefix=prefix)
app.include_router(imagery.router, prefix=prefix)
app.include_router(detection.router, prefix=prefix)
app.include_router(change_detection.router, prefix=prefix)
app.include_router(encroachment.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(reports.router, prefix=prefix)


@app.get("/")
def root():
    return {
        "name": "TerraWatch",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": f"{prefix}/health",
        "disclaimer": (
            "Spatial overlaps and AI detections are indicators only and require human verification."
        ),
    }
