import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from udpt_common.db_init import run_versioned_migrations
from udpt_common.exceptions import AppError
from udpt_common.service_auth import install_service_auth

from app.api.router import api_router
from app.consumers.notification_consumer import start_notification_consumer
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_versioned_migrations(
        engine, Base, Path(__file__).resolve().parent.parent / "migrations"
    )
    consumer_task = asyncio.create_task(start_notification_consumer())
    yield
    consumer_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await consumer_task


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
