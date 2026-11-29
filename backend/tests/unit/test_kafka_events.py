import sys
from dataclasses import dataclass
from types import ModuleType, SimpleNamespace

import httpx
import pytest
import udpt_common.document_callbacks as document_callbacks
import udpt_common.kafka_events as kafka_events
from udpt_common.kafka_events import create_event_producer, publish_domain_event


def test_event_producer_requests_all_acks_and_idempotent_retries(monkeypatch):
    captured = {}

    class FakeAIOKafkaProducer:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_module = ModuleType("aiokafka")
    fake_module.AIOKafkaProducer = FakeAIOKafkaProducer
    monkeypatch.setitem(sys.modules, "aiokafka", fake_module)

    create_event_producer("kafka:9092")

    assert captured["bootstrap_servers"] == "kafka:9092"
    assert captured["acks"] == "all"
    assert captured["enable_idempotence"] is True
    assert captured["value_serializer"]({"ok": True}) == b'{"ok": true}'


@pytest.mark.asyncio
async def test_publish_domain_event_sends_stable_id_and_aggregate_key():
    class FakeProducer:
        sent = None

        async def send_and_wait(self, topic, value, *, key=None):
            self.sent = (topic, value, key)

    producer = FakeProducer()
    payload = {"entity_id": "contract-42", "action": "APPROVED"}

    assert await publish_domain_event(producer, "CONTRACT_APPROVED", payload, event_id="evt-1") == (
        True,
        None,
    )
    assert producer.sent == (
        "udpt.domain.events",
        {"event_id": "evt-1", "event_type": "CONTRACT_APPROVED", "payload": payload},
        b"contract-42",
    )


@dataclass(frozen=True)
class FakeTopicPartition:
    topic: str
    partition: int


class FakeConsumer:
    def __init__(self, timeline=None):
        self.commits = []
        self.timeline = timeline if timeline is not None else []

    async def commit(self, offsets):
        self.commits.append(offsets)
        self.timeline.append("commit")


class FakeDlqProducer:
    def __init__(self, timeline=None, fail=False):
        self.sent = []
        self.timeline = timeline if timeline is not None else []
        self.fail = fail

    async def send_and_wait(self, topic, value, *, key=None):
        self.timeline.append("dlq")
        if self.fail:
            raise RuntimeError("broker unavailable")
        self.sent.append((topic, value, key))


def install_fake_topic_partition(monkeypatch):
    fake_module = ModuleType("aiokafka")
    fake_module.TopicPartition = FakeTopicPartition
    monkeypatch.setitem(sys.modules, "aiokafka", fake_module)


@pytest.mark.asyncio
async def test_consumer_commits_next_offset_only_after_handler_succeeds(monkeypatch):
    install_fake_topic_partition(monkeypatch)
    kafka_events._CONSUMER_METRICS.pop("test-success", None)
    consumer = FakeConsumer()
    producer = FakeDlqProducer()
    message = SimpleNamespace(
        topic=kafka_events.DOMAIN_EVENTS_TOPIC,
        partition=2,
        offset=8,
        value={"event_id": "evt-9", "event_type": "CONTRACT_APPROVED", "payload": {"id": "c-1"}},
    )
    handled = []

    async def handler(event_type, payload):
        handled.append((event_type, payload))

    await kafka_events._handle_consumer_message(
        consumer, producer, "test-success", message, handler
    )

    assert handled == [("CONTRACT_APPROVED", {"id": "c-1", "_event_id": "evt-9"})]
    assert consumer.commits == [{FakeTopicPartition(kafka_events.DOMAIN_EVENTS_TOPIC, 2): 9}]
    assert producer.sent == []
    assert kafka_events.get_domain_consumer_metrics("test-success")["processed_total"] == 1


@pytest.mark.asyncio
async def test_poison_event_retries_then_publishes_dlq_before_committing(monkeypatch):
    install_fake_topic_partition(monkeypatch)
    kafka_events._CONSUMER_METRICS.pop("test-poison", None)
    timeline = []
    consumer = FakeConsumer(timeline)
    producer = FakeDlqProducer(timeline)
    message = SimpleNamespace(
        topic=kafka_events.DOMAIN_EVENTS_TOPIC,
        partition=0,
        offset=11,
        value={"event_id": "evt-poison", "event_type": "BAD_EVENT", "payload": {}},
    )
    attempts = 0

    async def handler(_event_type, _payload):
        nonlocal attempts
        attempts += 1
        raise ValueError("do not include raw exception text in DLQ")

    await kafka_events._handle_consumer_message(
        consumer, producer, "test-poison", message, handler, retry_delays=(0, 0)
    )

    assert attempts == kafka_events.CONSUMER_HANDLER_MAX_ATTEMPTS
    assert timeline == ["dlq", "commit"]
    assert producer.sent[0][0] == kafka_events.DOMAIN_EVENTS_DLQ_TOPIC
    assert producer.sent[0][1]["event"]["event_id"] == "evt-poison"
    assert producer.sent[0][1]["failure"]["error_type"] == "ValueError"
    assert "do not include raw exception text" not in str(producer.sent[0][1])
    assert producer.sent[0][2] == producer.sent[0][1]["dead_letter_id"].encode("ascii")
    assert consumer.commits == [{FakeTopicPartition(kafka_events.DOMAIN_EVENTS_TOPIC, 0): 12}]
    assert kafka_events.get_domain_consumer_metrics("test-poison")["dead_letter_total"] == 1


@pytest.mark.asyncio
async def test_consumer_does_not_commit_when_dlq_publish_fails(monkeypatch):
    install_fake_topic_partition(monkeypatch)
    consumer = FakeConsumer()
    producer = FakeDlqProducer(fail=True)
    message = SimpleNamespace(
        topic=kafka_events.DOMAIN_EVENTS_TOPIC,
        partition=0,
        offset=3,
        value={"event_id": "evt-retry", "event_type": "BAD_EVENT", "payload": {}},
    )

    async def handler(_event_type, _payload):
        raise ValueError("transiently broken")

    with pytest.raises(RuntimeError, match="broker unavailable"):
        await kafka_events._handle_consumer_message(
            consumer, producer, "test-dlq-unavailable", message, handler, retry_delays=(0, 0)
        )

    assert consumer.commits == []


@pytest.mark.asyncio
async def test_malformed_envelope_is_dead_lettered_instead_of_silently_dropped(monkeypatch):
    install_fake_topic_partition(monkeypatch)
    consumer = FakeConsumer()
    producer = FakeDlqProducer()
    message = SimpleNamespace(
        topic=kafka_events.DOMAIN_EVENTS_TOPIC,
        partition=1,
        offset=4,
        value={"payload": "expected-object"},
    )
    handler_called = False

    async def handler(_event_type, _payload):
        nonlocal handler_called
        handler_called = True

    await kafka_events._handle_consumer_message(
        consumer, producer, "test-malformed", message, handler
    )

    assert handler_called is False
    failure = producer.sent[0][1]["failure"]
    assert failure["attempts"] == 0
    assert failure["error_type"] == "ValueError"
    assert failure["failed_at"]
    assert set(failure) == {"attempts", "error_type", "failed_at"}
    assert consumer.commits == [{FakeTopicPartition(kafka_events.DOMAIN_EVENTS_TOPIC, 1): 5}]


def test_consumer_lag_uses_committed_offsets_and_retention_start():
    partitions = {
        FakeTopicPartition("events", 0),
        FakeTopicPartition("events", 1),
        FakeTopicPartition("events", 2),
    }
    starts = {FakeTopicPartition("events", 0): 10, FakeTopicPartition("events", 1): 0}
    starts[FakeTopicPartition("events", 2)] = 10
    ends = {
        FakeTopicPartition("events", 0): 25,
        FakeTopicPartition("events", 1): 8,
        FakeTopicPartition("events", 2): 20,
    }
    committed = {
        FakeTopicPartition("events", 0): 20,
        FakeTopicPartition("events", 1): None,
        FakeTopicPartition("events", 2): 3,
    }

    assert kafka_events.calculate_consumer_lag(partitions, starts, ends, committed) == 23


@pytest.mark.asyncio
async def test_document_callback_raises_on_upstream_http_failure(monkeypatch):
    response = httpx.Response(
        503, request=httpx.Request("POST", "http://contract-service/callback")
    )

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return response

    monkeypatch.setattr(document_callbacks.httpx, "AsyncClient", lambda **_kwargs: FakeClient())

    with pytest.raises(httpx.HTTPStatusError):
        await document_callbacks.notify_document_status(
            document_type="CONTRACT",
            document_id="contract-1",
            workflow_status="APPROVED",
            service_urls={"CONTRACT": "http://contract-service"},
        )


@pytest.mark.asyncio
async def test_document_callback_fails_closed_when_owner_service_is_unconfigured():
    with pytest.raises(ValueError, match="No owning service configured"):
        await document_callbacks.notify_document_status(
            document_type="UNKNOWN_DOCUMENT",
            document_id="document-1",
            workflow_status="APPROVED",
            service_urls={},
        )
