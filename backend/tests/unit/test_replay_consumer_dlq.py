import pytest
import udpt_common.kafka_events as kafka_events

from scripts.replay_consumer_dlq import replay_record


@pytest.mark.asyncio
async def test_dlq_replay_rejects_malformed_event_before_starting_producer(monkeypatch):
    def unexpected_producer(_bootstrap_servers):
        raise AssertionError("producer must not start for malformed events")

    monkeypatch.setattr(kafka_events, "create_event_producer", unexpected_producer)

    with pytest.raises(ValueError, match="malformed"):
        await replay_record("kafka:9092", {"event": {"payload": "not-an-object"}})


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
