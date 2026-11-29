import asyncio
import importlib
import sys
from pathlib import Path

import httpx
import pytest
from udpt_common.kafka_events import DOMAIN_EVENTS_DLQ_TOPIC

from backend.gateway.app.services.observability import (
    combine_status,
    has_observability_access,
    probe_http,
    probe_kafka_dlq,
    probe_tcp,
)

ROOT = Path(__file__).resolve().parents[3]
GATEWAY_PACKAGE = str(ROOT / "backend/gateway")
saved_app_modules = {
    module_name: module
    for module_name, module in sys.modules.items()
    if module_name == "app" or module_name.startswith("app.")
}
for module_name in saved_app_modules:
    del sys.modules[module_name]
sys.path.insert(0, GATEWAY_PACKAGE)
try:
    observability_api = importlib.import_module("app.api.observability")
finally:
    for module_name in tuple(sys.modules):
        if module_name == "app" or module_name.startswith("app."):
            del sys.modules[module_name]
    sys.modules.update(saved_app_modules)
    sys.path.remove(GATEWAY_PACKAGE)


def test_observability_is_limited_to_directors_and_admins():
    assert has_observability_access({"roles": ["DIRECTOR"]})
    assert has_observability_access({"roles": ["SALES_STAFF", "ADMIN"]})
    assert not has_observability_access({"roles": ["SALES_STAFF"]})
    assert not has_observability_access({"roles": []})


@pytest.mark.asyncio
async def test_http_probe_returns_only_safe_outbox_metrics():
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(
            200,
            json={
                "status": "ok",
                "service": "contract-service",
                "pending_outbox_events": 3,
                "dead_letter_events": 1,
                "oldest_pending_age_seconds": 12.5,
                "database_password": "must-not-escape",
            },
        )
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await probe_http(client, "http://contract-service/health/outbox")

    assert result["status"] == "ok"
    assert result["latency_ms"] is not None
    assert result["metrics"] == {
        "pending_outbox_events": 3,
        "dead_letter_events": 1,
        "oldest_pending_age_seconds": 12.5,
    }
    assert "database_password" not in result


@pytest.mark.asyncio
async def test_http_probe_extracts_safe_consumer_lag_metrics():
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(
            200,
            json={
                "status": "ok",
                "consumer": {
                    "status": "ok",
                    "lag_status": "ok",
                    "consumer_lag": 7,
                    "dead_letter_total": 2,
                    "processed_total": 30,
                    "assigned_partitions": 1,
                    "lag_sampled_at": "2026-11-28T09:30:00+00:00",
                    "last_error_type": "Sensitive internal exception",
                },
            },
        )
    )
    async with httpx.AsyncClient(transport=transport) as client:
        result = await probe_http(client, "http://audit-service/health")

    assert result["metrics"] == {
        "consumer_status": "ok",
        "consumer_lag_status": "ok",
        "consumer_lag": 7,
        "consumer_dead_letter_total": 2,
        "consumer_processed_total": 30,
        "consumer_assigned_partitions": 1,
        "consumer_lag_sampled_at": "2026-11-28T09:30:00+00:00",
    }
    assert "Sensitive internal exception" not in str(result)


@pytest.mark.asyncio
async def test_http_probe_marks_server_errors_unavailable():
    transport = httpx.MockTransport(lambda _request: httpx.Response(503))
    async with httpx.AsyncClient(transport=transport) as client:
        result = await probe_http(client, "http://workflow-service/health")

    assert result["status"] == "unavailable"
    assert result["detail"] == "HTTP 503"


def test_outbox_failure_degrades_a_healthy_service():
    assert combine_status({"status": "ok"}, {"status": "degraded"}) == "degraded"
    assert combine_status({"status": "unavailable"}, {"status": "ok"}) == "unavailable"
    assert combine_status({"status": "ok"}, {"status": "ok"}) == "ok"


@pytest.mark.asyncio
async def test_kafka_probe_checks_endpoint_without_returning_address(monkeypatch):
    class Writer:
        closed = False

        def close(self):
            self.closed = True

        async def wait_closed(self):
            return None

    writer = Writer()

    async def open_connection(host: str, port: int):
        assert (host, port) == ("kafka.internal", 9092)
        return object(), writer

    monkeypatch.setattr(asyncio, "open_connection", open_connection)
    result = await probe_tcp("kafka.internal:9092")

    assert result["status"] == "ok"
    assert result["detail"] == "TCP endpoint reachable"
    assert "kafka.internal" not in str(result)
    assert writer.closed


@pytest.mark.asyncio
async def test_kafka_dlq_probe_counts_retained_topic_records(monkeypatch):
    import aiokafka

    class FakeConsumer:
        stopped = False

        async def start(self):
            return None

        def partitions_for_topic(self, topic):
            assert topic == DOMAIN_EVENTS_DLQ_TOPIC
            return {0, 1}

        async def beginning_offsets(self, partitions):
            return {partition: partition.partition * 10 for partition in partitions}

        async def end_offsets(self, partitions):
            return {partition: partition.partition * 10 + 7 for partition in partitions}

        async def stop(self):
            self.stopped = True

    consumer = FakeConsumer()

    def make_consumer(**kwargs):
        assert kwargs["bootstrap_servers"] == "kafka.internal:9092"
        assert kwargs["enable_auto_commit"] is False
        return consumer

    monkeypatch.setattr(aiokafka, "AIOKafkaConsumer", make_consumer)
    result = await probe_kafka_dlq("kafka.internal:9092")

    assert result["status"] == "ok"
    assert result["dlq_retained_records"] == 14
    assert result["latency_ms"] is not None
    assert consumer.stopped
    assert "kafka.internal" not in str(result)


@pytest.mark.asyncio
async def test_kafka_dlq_probe_degrades_when_topic_is_missing(monkeypatch):
    import aiokafka

    class FakeConsumer:
        async def start(self):
            return None

        def partitions_for_topic(self, _topic):
            return None

        async def stop(self):
            return None

    monkeypatch.setattr(aiokafka, "AIOKafkaConsumer", lambda **_kwargs: FakeConsumer())
    result = await probe_kafka_dlq("kafka.internal:9092")

    assert result["status"] == "degraded"
    assert result["dlq_retained_records"] is None
    assert "topic metadata unavailable" in result["detail"].lower()


@pytest.mark.asyncio
async def test_kafka_dlq_probe_fails_closed_on_broker_error(monkeypatch):
    import aiokafka

    class FakeConsumer:
        async def start(self):
            raise OSError("private broker address should not escape")

    monkeypatch.setattr(aiokafka, "AIOKafkaConsumer", lambda **_kwargs: FakeConsumer())
    result = await probe_kafka_dlq("kafka.internal:9092")

    assert result["status"] == "unavailable"
    assert result["dlq_retained_records"] is None
    assert "kafka.internal" not in str(result)


@pytest.mark.asyncio
async def test_observability_overview_reports_durable_dlq_topic_depth(monkeypatch):
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    async def service_probe(_client, target):
        return {
            "id": target[0],
            "name": target[1],
            "group": target[2],
            "status": "ok",
            "latency_ms": 1,
            "detail": None,
            "outbox": None,
            "consumer": None,
        }

    async def redis_probe():
        return {
            "id": "redis",
            "name": "Redis",
            "group": "infrastructure",
            "status": "ok",
            "latency_ms": 1,
            "detail": "PING acknowledged",
            "outbox": None,
        }

    async def kafka_probe(_bootstrap_servers):
        return {
            "status": "ok",
            "latency_ms": 2,
            "detail": "Kafka metadata available",
            "dlq_retained_records": 12,
        }

    monkeypatch.setattr(observability_api.httpx, "AsyncClient", lambda **_kwargs: FakeClient())
    monkeypatch.setattr(observability_api, "_probe_service", service_probe)
    monkeypatch.setattr(observability_api, "_probe_redis", redis_probe)
    monkeypatch.setattr(observability_api, "probe_kafka_dlq", kafka_probe)

    response = await observability_api.observability_overview({"roles": ["DIRECTOR"]})
    kafka_component = next(
        component for component in response["data"]["components"] if component["id"] == "kafka"
    )

    assert kafka_component["dlq_retained_records"] == 12
    assert response["data"]["summary"]["consumer_dlq_retained_records"] == 12
