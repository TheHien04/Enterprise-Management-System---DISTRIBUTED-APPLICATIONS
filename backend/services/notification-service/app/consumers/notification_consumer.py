import asyncio
import logging

from app.core.config import settings
from app.db.session import SessionLocal
from app.repositories.notification_repo import NotificationRepository
from app.schemas.notification import NotificationCreate
from app.services.event_notifications import (
    build_customer_shipment_notification,
    build_notification_payload,
)
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def handle_domain_event(event_type: str | None, payload: dict) -> None:
    notification_payloads = [
        build_notification_payload(event_type, payload),
        build_customer_shipment_notification(event_type, payload),
    ]
    notification_payloads = [item for item in notification_payloads if item is not None]
    if not notification_payloads:
        return
    async with SessionLocal() as session:
        service = NotificationService(NotificationRepository(session))
        for notification_payload in notification_payloads:
            if notification_payload[
                "event_type"
            ] == "SHIPMENT_UPDATE" and not await service.shipment_updates_enabled(
                notification_payload["user_id"]
            ):
                continue
            await service.create(NotificationCreate(**notification_payload))
        await session.commit()


async def start_notification_consumer() -> None:
    from udpt_common.kafka_events import run_domain_event_consumer

    while True:
        try:
            await run_domain_event_consumer(
                settings.kafka_bootstrap_servers,
                "notification-service",
                handle_domain_event,
            )
        except Exception as exc:
            logger.warning("Notification Kafka consumer restarting: %s", exc)
            await asyncio.sleep(5)
