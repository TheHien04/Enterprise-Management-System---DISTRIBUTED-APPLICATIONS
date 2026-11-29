"""Transactional outbox — persist events in the same DB transaction, relay to Kafka asynchronously."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Integer, String, Text, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from udpt_common.kafka_events import EventProducer

logger = logging.getLogger(__name__)
MAX_OUTBOX_ATTEMPTS = 30
MAX_OUTBOX_RETRY_DELAY_SECONDS = 3600


def outbox_retry_delay_seconds(attempt: int) -> int:
    """Exponential retry delay, capped at one hour."""
    return min(2 ** max(attempt, 0), MAX_OUTBOX_RETRY_DELAY_SECONDS)


def make_outbox_model(base: type) -> type:
    """Factory: attach OutboxEvent to a service's declarative Base."""

    class OutboxEvent(base):  # type: ignore[misc, valid-type]
        __tablename__ = "outbox_events"

        id: Mapped[uuid.UUID] = mapped_column(
            PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
        )
        event_type: Mapped[str] = mapped_column(String(128), index=True)
        payload: Mapped[dict] = mapped_column(JSONB)
        status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
        retry_count: Mapped[int] = mapped_column(Integer, default=0)
        created_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), server_default=func.now()
        )
        published_at: Mapped[datetime | None] = mapped_column(
            DateTime(timezone=True), nullable=True
        )
        next_attempt_at: Mapped[datetime] = mapped_column(
            DateTime(timezone=True), server_default=func.now(), nullable=False
        )
        last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    return OutboxEvent


async def enqueue_domain_event(
    session: AsyncSession,
    OutboxEvent: type,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    session.add(OutboxEvent(event_type=event_type, payload=payload, status="PENDING"))


async def relay_outbox_batch(
    session: AsyncSession,
    OutboxEvent: type,
    producer: EventProducer,
    limit: int = 50,
) -> int:
    from udpt_common.kafka_events import publish_domain_event

    result = await session.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.status == "PENDING", OutboxEvent.next_attempt_at <= func.now())
        .order_by(OutboxEvent.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    events = list(result)
    published = 0
    for event in events:
        ok, error_type = await publish_domain_event(
            producer,
            event.event_type,
            event.payload,
            event_id=str(event.id),
        )
        if ok:
            event.status = "PUBLISHED"
            event.published_at = datetime.now(UTC)
            event.last_error = None
            published += 1
        else:
            event.retry_count += 1
            event.last_error = error_type
            if event.retry_count >= MAX_OUTBOX_ATTEMPTS:
                event.status = "DEAD_LETTER"
                logger.error(
                    "Outbox event moved to dead letter id=%s event_type=%s attempts=%s",
                    event.id,
                    event.event_type,
                    event.retry_count,
                )
            else:
                from datetime import timedelta

                event.next_attempt_at = datetime.now(UTC) + timedelta(
                    seconds=outbox_retry_delay_seconds(event.retry_count)
                )
    return published


async def run_outbox_relay_loop(
    session_factory: async_sessionmaker[AsyncSession],
    OutboxEvent: type,
    bootstrap_servers: str,
    interval_seconds: float = 2.0,
    stop_event: asyncio.Event | None = None,
) -> None:
    from udpt_common.kafka_events import create_event_producer

    producer = None
    try:
        while True:
            if stop_event and stop_event.is_set():
                break
            try:
                if producer is None:
                    producer = create_event_producer(bootstrap_servers)
                    await producer.start()
                async with session_factory() as session:
                    count = await relay_outbox_batch(session, OutboxEvent, producer)
                    await session.commit()
                    if count:
                        logger.info("Outbox relay published %s event(s)", count)
            except Exception as exc:
                logger.warning("Outbox relay loop error: %s", exc)
                if producer is not None:
                    try:
                        await producer.stop()
                    except Exception:
                        logger.debug("Outbox producer cleanup failed", exc_info=True)
                    producer = None
            await asyncio.sleep(interval_seconds)
    finally:
        if producer is not None:
            try:
                await producer.stop()
            except Exception:
                logger.debug("Outbox producer cleanup failed", exc_info=True)


def start_outbox_relay(
    session_factory: async_sessionmaker[AsyncSession],
    OutboxEvent: type,
    bootstrap_servers: str,
    interval_seconds: float = 2.0,
) -> tuple[asyncio.Task, asyncio.Event]:
    stop_event = asyncio.Event()
    task = asyncio.create_task(
        run_outbox_relay_loop(
            session_factory, OutboxEvent, bootstrap_servers, interval_seconds, stop_event
        )
    )
    return task, stop_event
