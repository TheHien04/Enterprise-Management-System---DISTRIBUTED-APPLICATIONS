from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Notification, NotificationPreference


class NotificationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: str) -> list[Notification]:
        result = await self.session.scalars(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
        )
        return list(result)

    async def get_by_id(self, notification_id: UUID) -> Notification | None:
        return await self.session.get(Notification, notification_id)

    async def get_by_source_event_id(self, event_id: str) -> Notification | None:
        result = await self.session.scalars(
            select(Notification).where(Notification.source_event_id == event_id).limit(1)
        )
        return result.first()

    async def add(self, notification: Notification) -> Notification:
        self.session.add(notification)
        await self.session.flush()
        return notification

    async def get_preferences(self, user_id: str) -> NotificationPreference | None:
        return await self.session.get(NotificationPreference, user_id)

    async def set_shipment_updates_preference(
        self, user_id: str, enabled: bool
    ) -> NotificationPreference:
        from sqlalchemy import func
        from sqlalchemy.dialects.postgresql import insert

        stmt = (
            insert(NotificationPreference)
            .values(user_id=user_id, customer_shipment_updates_enabled=enabled)
            .on_conflict_do_update(
                index_elements=[NotificationPreference.user_id],
                set_={
                    "customer_shipment_updates_enabled": enabled,
                    "updated_at": func.now(),
                },
            )
            .returning(NotificationPreference)
        )
        result = await self.session.scalar(stmt)
        return result
