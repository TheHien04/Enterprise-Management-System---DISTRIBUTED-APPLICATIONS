"""Durable forward-recovery relay for workflow-owned document status callbacks."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy import func as sqlfunc

from app.models.entities import WorkflowStatusDelivery

logger = logging.getLogger(__name__)

DELIVERY_POLL_SECONDS = 0.5
DELIVERY_LEASE_SECONDS = 45
DELIVERY_MAX_ATTEMPTS = 12
DELIVERY_BATCH_SIZE = 20
DELIVERY_RETRY_BASE_SECONDS = 2
DELIVERY_RETRY_MAX_SECONDS = 3600


@dataclass(frozen=True)
class DeliveryJob:
    id: object
    document_type: str
    document_id: str
    workflow_status: str
    attempts: int


def delivery_retry_delay(attempt: int) -> int:
    """Bounded exponential backoff; the first failed attempt waits two seconds."""
    exponent = max(0, attempt - 1)
    return min(DELIVERY_RETRY_BASE_SECONDS * (2**exponent), DELIVERY_RETRY_MAX_SECONDS)


async def claim_due_deliveries(
    session_factory,
    *,
    now: datetime | None = None,
    batch_size: int = DELIVERY_BATCH_SIZE,
) -> list[DeliveryJob]:
    now = now or datetime.now(UTC)
    eligible = or_(
        and_(
            WorkflowStatusDelivery.status == "PENDING",
            WorkflowStatusDelivery.next_attempt_at <= now,
        ),
        and_(
            WorkflowStatusDelivery.status == "PROCESSING",
            WorkflowStatusDelivery.lease_expires_at <= now,
        ),
    )
    async with session_factory() as session:
        result = await session.scalars(
            select(WorkflowStatusDelivery)
            .where(eligible)
            .order_by(WorkflowStatusDelivery.created_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        rows = list(result)
        for row in rows:
            row.status = "PROCESSING"
            row.attempts += 1
            row.lease_expires_at = now + timedelta(seconds=DELIVERY_LEASE_SECONDS)
        await session.commit()
        return [
            DeliveryJob(
                id=row.id,
                document_type=row.document_type,
                document_id=row.document_id,
                workflow_status=row.workflow_status,
                attempts=row.attempts,
            )
            for row in rows
        ]


async def _record_delivery_result(
    session_factory,
    job: DeliveryJob,
    *,
    delivered: bool,
    error_type: str | None = None,
    now: datetime | None = None,
) -> None:
    now = now or datetime.now(UTC)
    async with session_factory() as session:
        row = await session.get(WorkflowStatusDelivery, job.id, with_for_update=True)
        # A worker whose lease expired must not overwrite a newer worker's result.
        if not row or row.status != "PROCESSING" or row.attempts != job.attempts:
            return
        row.lease_expires_at = None
        if delivered:
            row.status = "DELIVERED"
            row.delivered_at = now
            row.last_error_type = None
        else:
            row.last_error_type = error_type
            if job.attempts >= DELIVERY_MAX_ATTEMPTS:
                row.status = "DEAD_LETTER"
            else:
                row.status = "PENDING"
                row.next_attempt_at = now + timedelta(seconds=delivery_retry_delay(job.attempts))
        await session.commit()


async def dispatch_due_deliveries(
    session_factory,
    service_urls: dict[str, str],
    *,
    sender=None,
    now: datetime | None = None,
) -> int:
    """Claim and deliver a batch; duplicate callbacks are safe at owner services."""
    if sender is None:
        from udpt_common.document_callbacks import notify_document_status

        sender = notify_document_status
    jobs = await claim_due_deliveries(session_factory, now=now)
    for job in jobs:
        try:
            await sender(
                document_type=job.document_type,
                document_id=job.document_id,
                workflow_status=job.workflow_status,
                service_urls=service_urls,
            )
        except Exception as exc:
            await _record_delivery_result(
                session_factory,
                job,
                delivered=False,
                error_type=type(exc).__name__,
                now=now,
            )
            logger.warning(
                "Workflow status callback deferred workflow_delivery=%s document_type=%s "
                "status=%s attempt=%s error_type=%s",
                job.id,
                job.document_type,
                job.workflow_status,
                job.attempts,
                type(exc).__name__,
            )
        else:
            await _record_delivery_result(session_factory, job, delivered=True, now=now)
    return len(jobs)


async def run_status_delivery_relay(
    session_factory,
    service_urls: dict[str, str],
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            dispatched = await dispatch_due_deliveries(session_factory, service_urls)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("Workflow callback relay failed error_type=%s", type(exc).__name__)
            dispatched = 0
        if not dispatched:
            with suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=DELIVERY_POLL_SECONDS)


def start_status_delivery_relay(session_factory, service_urls: dict[str, str]):
    stop_event = asyncio.Event()
    task = asyncio.create_task(
        run_status_delivery_relay(session_factory, service_urls, stop_event),
        name="workflow-status-delivery-relay",
    )
    return task, stop_event


async def status_delivery_metrics(session_factory) -> dict:
    pending_states = {"PENDING", "PROCESSING"}
    async with session_factory() as session:
        pending = await session.scalar(
            select(sqlfunc.count())
            .select_from(WorkflowStatusDelivery)
            .where(WorkflowStatusDelivery.status.in_(pending_states))
        )
        dead_letters = await session.scalar(
            select(sqlfunc.count())
            .select_from(WorkflowStatusDelivery)
            .where(WorkflowStatusDelivery.status == "DEAD_LETTER")
        )
        oldest_age = await session.scalar(
            select(
                sqlfunc.extract(
                    "epoch",
                    sqlfunc.now() - sqlfunc.min(WorkflowStatusDelivery.created_at),
                )
            ).where(WorkflowStatusDelivery.status.in_(pending_states))
        )
    return {
        "pending_workflow_callbacks": int(pending or 0),
        "dead_letter_workflow_callbacks": int(dead_letters or 0),
        "oldest_workflow_callback_age_seconds": (
            int(oldest_age) if oldest_age is not None else None
        ),
    }
