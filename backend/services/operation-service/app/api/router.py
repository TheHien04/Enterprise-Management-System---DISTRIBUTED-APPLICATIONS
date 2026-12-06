from fastapi import APIRouter

from app.api.v1 import health, operations, quote_requests, reefer, shipments

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(operations.router)
api_router.include_router(shipments.router)
api_router.include_router(shipments.fedex_webhook_router)
api_router.include_router(reefer.router)
api_router.include_router(quote_requests.router)
