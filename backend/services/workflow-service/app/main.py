import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from udpt_common.db_init import run_versioned_migrations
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
from app.services.status_delivery_relay import (
    start_status_delivery_relay,
    status_delivery_metrics,
)

WORKFLOW_CALLBACK_TARGETS = {
    "CONTRACT": settings.contract_service_url,
    "APPENDIX": settings.contract_service_url,
    "PRICE_LIST": settings.pricing_service_url,
    "BILLING_SHEET": settings.billing_service_url,
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_versioned_migrations(
        engine, Base, Path(__file__).resolve().parent.parent / "migrations"
    )
    relay_task, stop_event = start_outbox_relay(
        SessionLocal, OutboxEvent, settings.kafka_bootstrap_servers
    )
    callback_task, callback_stop_event = start_status_delivery_relay(
        SessionLocal, WORKFLOW_CALLBACK_TARGETS
    )
    yield
    stop_event.set()
    relay_task.cancel()
    with suppress(asyncio.CancelledError):
        await relay_task
    callback_stop_event.set()
    callback_task.cancel()
    with suppress(asyncio.CancelledError):
        await callback_task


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
    callback_metrics = await status_delivery_metrics(SessionLocal)
    return {
        "status": "degraded"
        if (
            dead_letters
            or callback_metrics["dead_letter_workflow_callbacks"]
            or (oldest_age is not None and oldest_age >= OUTBOX_STALE_AFTER_SECONDS)
            or (
                callback_metrics["oldest_workflow_callback_age_seconds"] is not None
                and callback_metrics["oldest_workflow_callback_age_seconds"]
                >= OUTBOX_STALE_AFTER_SECONDS
            )
        )
        else "ok",
        "pending_outbox_events": pending,
        "dead_letter_events": dead_letters,
        "oldest_pending_age_seconds": oldest_age,
        **callback_metrics,
    }
