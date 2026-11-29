import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import DeclarativeBase
from udpt_common.outbox import (
    MAX_OUTBOX_ATTEMPTS,
    make_outbox_model,
    outbox_retry_delay_seconds,
    relay_outbox_batch,
    run_outbox_relay_loop,
)


class Base(DeclarativeBase):
    pass


OutboxEvent = make_outbox_model(Base)


class FakeResult:
    def __init__(self, values):
        self.values = values

    def __iter__(self):
        return iter(self.values)


class FakeSession:
    async def scalars(self, _statement):
        return FakeResult([self.event])


@pytest.mark.parametrize(
    ("attempt", "expected"),
    [(0, 1), (1, 2), (2, 4), (10, 1024), (11, 2048), (20, 3600)],
)
def test_outbox_retry_delay_is_exponential_and_bounded(attempt, expected):
    assert outbox_retry_delay_seconds(attempt) == expected


@pytest.mark.asyncio
async def test_outbox_failure_schedules_backoff_and_records_safe_error_type(monkeypatch):
    event = OutboxEvent(status="PENDING", retry_count=0, payload={})
    session = FakeSession()
    session.event = event

    async def publish(*_args, **_kwargs):
        return False, "KafkaTimeoutError"

    monkeypatch.setattr("udpt_common.kafka_events.publish_domain_event", publish)
    before = datetime.now(UTC)
    await relay_outbox_batch(session, OutboxEvent, "kafka:9092")

    assert event.status == "PENDING"
    assert event.retry_count == 1
    assert event.last_error == "KafkaTimeoutError"
    assert (
        before + timedelta(seconds=2)
        <= event.next_attempt_at
        <= datetime.now(UTC) + timedelta(seconds=2)
    )


@pytest.mark.asyncio
async def test_outbox_success_marks_published_and_clears_prior_error(monkeypatch):
    event = OutboxEvent(status="PENDING", retry_count=2, payload={}, last_error="KafkaTimeoutError")
    session = FakeSession()
    session.event = event

    async def publish(*_args, **_kwargs):
        return True, None

    monkeypatch.setattr("udpt_common.kafka_events.publish_domain_event", publish)
    assert await relay_outbox_batch(session, OutboxEvent, "kafka:9092") == 1
    assert event.status == "PUBLISHED"
    assert event.published_at is not None
    assert event.last_error is None


@pytest.mark.asyncio
async def test_outbox_moves_to_dead_letter_at_retry_limit(monkeypatch):
    event = OutboxEvent(status="PENDING", retry_count=MAX_OUTBOX_ATTEMPTS - 1, payload={})
    session = FakeSession()
    session.event = event

    async def publish(*_args, **_kwargs):
        return False, "KafkaConnectionError"

    monkeypatch.setattr("udpt_common.kafka_events.publish_domain_event", publish)
    await relay_outbox_batch(session, OutboxEvent, "kafka:9092")
    assert event.status == "DEAD_LETTER"
    assert event.retry_count == MAX_OUTBOX_ATTEMPTS


@pytest.mark.asyncio
async def test_relay_reuses_and_closes_one_long_lived_producer(monkeypatch):
    stop_event = asyncio.Event()
    created = []
    batch_count = 0

    class FakeProducer:
        started = 0
        stopped = 0

        async def start(self):
            self.started += 1

        async def stop(self):
            self.stopped += 1

    class EmptySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def scalars(self, _statement):
            return FakeResult([])

        async def commit(self):
            return None

    def producer_factory(_bootstrap_servers):
        producer = FakeProducer()
        created.append(producer)
        return producer

    def session_factory():
        nonlocal batch_count
        batch_count += 1
        if batch_count == 2:
            stop_event.set()
        return EmptySession()

    monkeypatch.setattr("udpt_common.kafka_events.create_event_producer", producer_factory)

    await run_outbox_relay_loop(
        session_factory,
        OutboxEvent,
        "kafka:9092",
        interval_seconds=0,
        stop_event=stop_event,
    )

    assert batch_count == 2
    assert len(created) == 1
    assert created[0].started == 1
    assert created[0].stopped == 1
