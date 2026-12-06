import pytest
import udpt_common.kafka_events as kafka_events

from scripts.replay_consumer_dlq import decode_dead_letter_record, replay_record


@pytest.mark.parametrize(
    "raw",
    [b"not-json", b"[]", None],
)
def test_dlq_decoder_fails_with_source_offset_for_invalid_records(raw):
    with pytest.raises(ValueError, match="partition=2 offset=17"):
        decode_dead_letter_record(raw, partition=2, offset=17)


@pytest.mark.asyncio
async def test_dlq_replay_rejects_malformed_event_before_starting_producer(monkeypatch):
    def unexpected_producer(_bootstrap_servers):
        raise AssertionError("producer must not start for malformed events")

    monkeypatch.setattr(kafka_events, "create_event_producer", unexpected_producer)

    with pytest.raises(ValueError, match="malformed"):
        await replay_record(
            "kafka:9092",
            {
                "event": {
                    "event_id": "source-event-1",
                    "event_type": "CONTRACT_APPROVED",
                    "payload": "not-an-object",
                }
            },
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "event_id",
    [None, "", " " * 4, "e" * 37],
)
async def test_dlq_replay_refuses_events_without_storage_safe_dedupe_id(monkeypatch, event_id):
    def unexpected_producer(_bootstrap_servers):
        raise AssertionError("producer must not start when consumers cannot deduplicate")

    monkeypatch.setattr(kafka_events, "create_event_producer", unexpected_producer)

    with pytest.raises(ValueError, match="deduplicate"):
        await replay_record(
            "kafka:9092",
            {
                "event": {
                    "event_id": event_id,
                    "event_type": "CONTRACT_APPROVED",
                    "payload": {},
                }
            },
        )


@pytest.mark.asyncio
async def test_dlq_replay_stops_producer_when_publish_fails(monkeypatch):
    timeline = []

    class FailingProducer:
        async def start(self):
            timeline.append("start")

        async def send_and_wait(self, *_args, **_kwargs):
            timeline.append("send")
            raise RuntimeError("broker unavailable")

        async def stop(self):
            timeline.append("stop")

    monkeypatch.setattr(kafka_events, "create_event_producer", lambda _bootstrap: FailingProducer())

    with pytest.raises(RuntimeError, match="broker unavailable"):
        await replay_record(
            "kafka:9092",
            {
                "event": {
                    "event_id": "source-event-1",
                    "event_type": "CONTRACT_APPROVED",
                    "payload": {},
                }
            },
        )

    assert timeline == ["start", "send", "stop"]


@pytest.mark.asyncio
async def test_dlq_replay_republishes_original_event_and_closes_producer(monkeypatch):
    timeline = []

    class FakeProducer:
        async def start(self):
            timeline.append("start")

        async def send_and_wait(self, topic, value, *, key=None):
            timeline.append(("send", topic, value, key))

        async def stop(self):
            timeline.append("stop")

    event = {
        "event_id": "source-event-1",
        "event_type": "CONTRACT_APPROVED",
        "payload": {"entity_id": "contract-9"},
    }
    monkeypatch.setattr(kafka_events, "create_event_producer", lambda _bootstrap: FakeProducer())

    await replay_record(
        "kafka:9092",
        {"event": event},
    )

    assert timeline == [
        "start",
        ("send", kafka_events.DOMAIN_EVENTS_TOPIC, event, b"contract-9"),
        "stop",
    ]
