import asyncio
import hashlib
import json
import logging
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, Protocol

logger = logging.getLogger(__name__)

DOMAIN_EVENTS_TOPIC = "udpt.domain.events"
DOMAIN_EVENTS_DLQ_TOPIC = "udpt.domain.events.dlq"
OUTBOX_STALE_AFTER_SECONDS = 300
CONSUMER_HANDLER_MAX_ATTEMPTS = 3
CONSUMER_RETRY_DELAYS_SECONDS = (1, 2)
CONSUMER_LAG_SAMPLE_SECONDS = 10

_CONSUMER_METRICS: dict[str, dict[str, Any]] = {}


class EventProducer(Protocol):
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def send_and_wait(
        self, topic: str, value: dict[str, Any], *, key: bytes | None = None
    ) -> Any: ...


def create_event_producer(bootstrap_servers: str) -> EventProducer:
    """Create a long-lived producer configured to request replicated acknowledgements."""
    from aiokafka import AIOKafkaProducer

    return AIOKafkaProducer(
        bootstrap_servers=bootstrap_servers,
        value_serializer=lambda value: json.dumps(value).encode("utf-8"),
        acks="all",
        enable_idempotence=True,
    )


def event_partition_key(payload: dict[str, Any], event_id: str | None = None) -> bytes | None:
    """Keep events for one aggregate in the same Kafka partition when keyed partitioning is enabled."""
    aggregate_id = payload.get("entity_id") or payload.get("reference_id") or event_id
    return str(aggregate_id).encode() if aggregate_id else None


async def publish_domain_event(
    producer: EventProducer,
    event_type: str,
    payload: dict[str, Any],
    *,
    event_id: str | None = None,
) -> tuple[bool, str | None]:
    """Publish a domain event, returning success and a safe error type when it fails."""
    try:
        await producer.send_and_wait(
            DOMAIN_EVENTS_TOPIC,
            {"event_id": event_id, "event_type": event_type, "payload": payload},
            key=event_partition_key(payload, event_id),
        )
        return True, None
    except Exception as exc:
        error_type = type(exc).__name__
        logger.warning("Kafka publish failed error_type=%s", error_type)
        return False, error_type


async def count_pending_outbox(session_factory, OutboxEvent) -> int:
    """Count PENDING outbox rows (for SC-07 / health checks)."""
    from sqlalchemy import func as sqlfunc
    from sqlalchemy import select

    async with session_factory() as session:
        result = await session.scalar(
            select(sqlfunc.count()).select_from(OutboxEvent).where(OutboxEvent.status == "PENDING")
        )
        return int(result or 0)


async def count_dead_letter_outbox(session_factory, OutboxEvent) -> int:
    """Count outbox events that require operator review and explicit replay."""
    from sqlalchemy import func as sqlfunc
    from sqlalchemy import select

    async with session_factory() as session:
        result = await session.scalar(
            select(sqlfunc.count())
            .select_from(OutboxEvent)
            .where(OutboxEvent.status == "DEAD_LETTER")
        )
        return int(result or 0)


async def oldest_pending_outbox_age_seconds(session_factory, OutboxEvent) -> int | None:
    """Return the age of the oldest pending event, or None when the queue is empty."""
    from sqlalchemy import func as sqlfunc
    from sqlalchemy import select

    async with session_factory() as session:
        age = await session.scalar(
            select(
                sqlfunc.extract("epoch", sqlfunc.now() - sqlfunc.min(OutboxEvent.created_at))
            ).where(OutboxEvent.status == "PENDING")
        )
        return int(age) if age is not None else None


def get_domain_consumer_metrics(group_id: str) -> dict[str, Any]:
    """Return a safe in-process snapshot of one consumer's delivery metrics."""
    return {
        "status": "starting",
        "lag_status": "starting",
        "consumer_lag": None,
        "assigned_partitions": 0,
        "processed_total": 0,
        "failed_attempts_total": 0,
        "dead_letter_total": 0,
        "last_message_at": None,
        "lag_sampled_at": None,
        "last_error_type": None,
        **_CONSUMER_METRICS.get(group_id, {}),
    }


def calculate_consumer_lag(assignments, starts, ends, committed) -> int:
    """Sum uncommitted records across assigned partitions, respecting retained offsets."""
    return sum(
        max(
            0,
            ends[partition]
            - max(
                starts[partition],
                committed[partition] if committed[partition] is not None else starts[partition],
            ),
        )
        for partition in assignments
    )


async def _refresh_consumer_lag(consumer, group_id: str) -> None:
    """Poll committed offsets against broker end offsets; this is an approximate lag sample."""
    while True:
        try:
            assignments = consumer.assignment()
            if not assignments:
                _CONSUMER_METRICS.setdefault(group_id, {}).update(
                    lag_status="starting", consumer_lag=None, assigned_partitions=0
                )
            else:
                starts = await consumer.beginning_offsets(assignments)
                ends = await consumer.end_offsets(assignments)
                committed = {
                    partition: await consumer.committed(partition) for partition in assignments
                }
                lag = calculate_consumer_lag(assignments, starts, ends, committed)
                _CONSUMER_METRICS.setdefault(group_id, {}).update(
                    lag_status="ok",
                    consumer_lag=lag,
                    assigned_partitions=len(assignments),
                    lag_sampled_at=datetime.now(UTC).isoformat(),
                )
        except Exception as exc:
            _CONSUMER_METRICS.setdefault(group_id, {}).update(
                lag_status="degraded",
                consumer_lag=None,
                last_error_type=type(exc).__name__,
            )
            logger.warning(
                "Kafka lag sample failed group=%s error_type=%s", group_id, type(exc).__name__
            )
        await asyncio.sleep(CONSUMER_LAG_SAMPLE_SECONDS)


async def _handle_consumer_message(
    consumer,
    producer,
    group_id: str,
    message,
    handler,
    retry_delays: tuple[float, ...] = CONSUMER_RETRY_DELAYS_SECONDS,
) -> None:
    """Handle once or route a repeatedly failing record to a duplicate-tolerant DLQ."""
    from aiokafka import TopicPartition

    metrics = _CONSUMER_METRICS.setdefault(group_id, {})
    body = message.value
    payload: dict[str, Any] = {}
    event_type: str | None = None
    last_error: Exception | None = None
    if not isinstance(body, dict):
        last_error = ValueError("Malformed event envelope")
    else:
        event_type = body.get("event_type")
        raw_payload = body.get("payload", {})
        if (
            not isinstance(event_type, str)
            or not event_type.strip()
            or not isinstance(raw_payload, dict)
        ):
            last_error = ValueError("Malformed event envelope")
        else:
            payload = raw_payload
            if body.get("event_id"):
                payload = {**payload, "_event_id": str(body["event_id"])}

    attempts = 0
    if last_error is None:
        for attempt in range(1, CONSUMER_HANDLER_MAX_ATTEMPTS + 1):
            attempts = attempt
            try:
                await handler(event_type, payload)
            except Exception as exc:
                last_error = exc
                metrics["failed_attempts_total"] = metrics.get("failed_attempts_total", 0) + 1
                metrics["last_error_type"] = type(exc).__name__
                if attempt < CONSUMER_HANDLER_MAX_ATTEMPTS:
                    delay = (
                        retry_delays[min(attempt - 1, len(retry_delays) - 1)] if retry_delays else 0
                    )
                    await asyncio.sleep(delay)
                continue

            partition = TopicPartition(message.topic, message.partition)
            await consumer.commit({partition: message.offset + 1})
            metrics["status"] = "running"
            metrics["processed_total"] = metrics.get("processed_total", 0) + 1
            metrics["last_message_at"] = datetime.now(UTC).isoformat()
            return

    if last_error is None:
        raise RuntimeError("Consumer retry loop exited without a result")
    if attempts == 0:
        metrics["failed_attempts_total"] = metrics.get("failed_attempts_total", 0) + 1
        metrics["last_error_type"] = type(last_error).__name__

    source = f"{group_id}:{message.topic}:{message.partition}:{message.offset}"
    dead_letter_id = hashlib.sha256(source.encode("utf-8")).hexdigest()
    await producer.send_and_wait(
        DOMAIN_EVENTS_DLQ_TOPIC,
        {
            "dead_letter_id": dead_letter_id,
            "consumer_group": group_id,
            "source": {
                "topic": message.topic,
                "partition": message.partition,
                "offset": message.offset,
            },
            "event": body,
            "failure": {
                "attempts": attempts,
                "error_type": type(last_error).__name__,
                "failed_at": datetime.now(UTC).isoformat(),
            },
        },
        key=dead_letter_id.encode("ascii"),
    )
    partition = TopicPartition(message.topic, message.partition)
    await consumer.commit({partition: message.offset + 1})
    metrics["status"] = "running"
    metrics["dead_letter_total"] = metrics.get("dead_letter_total", 0) + 1
    metrics["last_message_at"] = datetime.now(UTC).isoformat()
    logger.error(
        "Kafka event sent to consumer DLQ group=%s event_id=%s error_type=%s",
        group_id,
        body.get("event_id") if isinstance(body, dict) else None,
        type(last_error).__name__,
    )


async def run_domain_event_consumer(
    bootstrap_servers: str,
    group_id: str,
    handler,
) -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        DOMAIN_EVENTS_TOPIC,
        bootstrap_servers=bootstrap_servers,
        group_id=group_id,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    producer = create_event_producer(bootstrap_servers)
    lag_task = None
    consumer_started = False
    producer_started = False
    try:
        await consumer.start()
        consumer_started = True
        await producer.start()
        producer_started = True
        _CONSUMER_METRICS[group_id] = {
            **get_domain_consumer_metrics(group_id),
            "status": "running",
        }
        lag_task = asyncio.create_task(_refresh_consumer_lag(consumer, group_id))
        async for message in consumer:
            await _handle_consumer_message(consumer, producer, group_id, message, handler)
    except asyncio.CancelledError:
        _CONSUMER_METRICS.setdefault(group_id, {})["status"] = "stopped"
        raise
    except Exception as exc:
        _CONSUMER_METRICS.setdefault(group_id, {}).update(
            status="degraded", last_error_type=type(exc).__name__
        )
        raise
    finally:
        if lag_task:
            lag_task.cancel()
            with suppress(asyncio.CancelledError):
                await lag_task
        try:
            if producer_started:
                await producer.stop()
        finally:
            if consumer_started:
                await consumer.stop()
