from uuid import UUID

from sqlalchemy.exc import IntegrityError
from udpt_common.exceptions import NotFoundError

from app.models.entities import Notification
from app.repositories.notification_repo import NotificationRepository
from app.schemas.notification import NotificationCreate, NotificationPreferences


class NotificationService:
    def __init__(self, repo: NotificationRepository):
        self.repo = repo

    async def list_by_user(self, user_id: str) -> list[Notification]:
        return await self.repo.list_by_user(user_id)

    async def get_preferences(self, user_id: str) -> NotificationPreferences:
        preference = await self.repo.get_preferences(user_id)
        if not preference:
            return NotificationPreferences(customer_shipment_updates_enabled=True)
        return NotificationPreferences.model_validate(preference, from_attributes=True)

    async def set_shipment_updates_preference(
        self, user_id: str, enabled: bool
    ) -> NotificationPreferences:
        preference = await self.repo.set_shipment_updates_preference(user_id, enabled)
        return NotificationPreferences.model_validate(preference, from_attributes=True)

    async def shipment_updates_enabled(self, user_id: str) -> bool:
        preference = await self.repo.get_preferences(user_id)
        return preference.customer_shipment_updates_enabled if preference else True

    async def create(self, payload: NotificationCreate) -> Notification:
        if payload.source_event_id:
            existing = await self.repo.get_by_source_event_id(payload.source_event_id)
            if existing:
                return existing
        notification = Notification(
            user_id=payload.user_id,
            title=payload.title,
            body=payload.body,
            event_type=payload.event_type,
            reference_id=payload.reference_id,
            source_event_id=payload.source_event_id,
        )
        try:
            return await self.repo.add(notification)
        except IntegrityError:
            await self.repo.session.rollback()
            if payload.source_event_id:
                existing = await self.repo.get_by_source_event_id(payload.source_event_id)
                if existing:
                    return existing
            raise

    async def mark_read(self, notification_id: UUID, user_id: str) -> Notification:
        notification = await self.repo.get_by_id(notification_id)
        if not notification:
            raise NotFoundError("Notification not found")
        if notification.user_id != user_id:
            # Do not reveal whether another user's notification ID exists.
            raise NotFoundError("Notification not found")
        notification.read = True
        return notification
