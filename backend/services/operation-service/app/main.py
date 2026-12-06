import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from udpt_common.db_init import run_versioned_migrations
from udpt_common.demo_seed import run_demo_seeders
from udpt_common.exceptions import AppError
from udpt_common.kafka_events import (
    OUTBOX_STALE_AFTER_SECONDS,
    count_dead_letter_outbox,
    count_pending_outbox,
    oldest_pending_outbox_age_seconds,
)
from udpt_common.outbox import start_outbox_relay
from udpt_common.service_auth import install_service_auth

from app.api.router import api_router
from app.core.config import settings
from app.db.base import Base, OutboxEvent
from app.db.session import SessionLocal, engine
from app.services.location_import import import_logistics_locations
from app.services.operation_service import seed_operation_data

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_versioned_migrations(
        engine, Base, Path(__file__).resolve().parent.parent / "migrations"
    )
    async with SessionLocal() as session:
        imported = await import_logistics_locations(session)
        await run_demo_seeders(settings.demo_mode, session, seed_operation_data)
        await session.commit()
        logger.info("Logistics location reference data synchronized: rows=%d", imported)
    relay_task, stop_event = start_outbox_relay(
        SessionLocal, OutboxEvent, settings.kafka_bootstrap_servers
    )
    yield
    stop_event.set()
    relay_task.cancel()
    with suppress(asyncio.CancelledError):
        await relay_task


app = FastAPI(
    title=settings.service_title,
    description=settings.service_description,
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": getattr(exc, "details", {}),
            },
        },
    )


app.include_router(api_router, prefix="/api/v1")
install_service_auth(app, settings.service_name)


@app.get("/health", tags=["Health"])
async def root_health():
    return {"status": "ok", "service": settings.service_name}


@app.get("/health/outbox", tags=["Health"])
async def outbox_health():
    pending = await count_pending_outbox(SessionLocal, OutboxEvent)
    dead_letters = await count_dead_letter_outbox(SessionLocal, OutboxEvent)
    oldest_age = await oldest_pending_outbox_age_seconds(SessionLocal, OutboxEvent)
    return {
        "status": "degraded"
        if dead_letters or (oldest_age is not None and oldest_age >= OUTBOX_STALE_AFTER_SECONDS)
        else "ok",
        "pending_outbox_events": pending,
        "dead_letter_events": dead_letters,
        "oldest_pending_age_seconds": oldest_age,
    }
