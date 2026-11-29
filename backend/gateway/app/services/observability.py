from __future__ import annotations

import asyncio
from contextlib import suppress
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from udpt_common.kafka_events import DOMAIN_EVENTS_DLQ_TOPIC


def has_observability_access(user: dict) -> bool:
    return bool(set(user.get("roles") or []).intersection({"DIRECTOR", "ADMIN"}))


async def probe_http(client: httpx.AsyncClient, url: str) -> dict:
    started = perf_counter()
    try:
        response = await client.get(url)
        latency_ms = round((perf_counter() - started) * 1000)
        if response.status_code >= 500:
            return {
                "status": "unavailable",
                "latency_ms": latency_ms,
                "detail": f"HTTP {response.status_code}",
            }
        if response.status_code >= 400:
            return {
                "status": "degraded",
                "latency_ms": latency_ms,
                "detail": f"HTTP {response.status_code}",
            }
        try:
            payload = response.json()
        except ValueError:
            return {
                "status": "degraded",
                "latency_ms": latency_ms,
                "detail": "Invalid health response",
            }
        upstream_status = (
            str(payload.get("status", "ok")).lower() if isinstance(payload, dict) else "ok"
        )
        status = "ok" if upstream_status == "ok" else "degraded"
        metric_keys = {
            "pending_outbox_events",
            "dead_letter_events",
            "oldest_pending_age_seconds",
            "pending",
            "published",
            "pending_workflow_callbacks",
            "dead_letter_workflow_callbacks",
            "oldest_workflow_callback_age_seconds",
        }
        metrics = {
            key: payload[key] for key in metric_keys if isinstance(payload, dict) and key in payload
        }
        consumer = payload.get("consumer") if isinstance(payload, dict) else None
        if isinstance(consumer, dict):
            metrics.update(
                {
                    "consumer_status": consumer.get("status"),
                    "consumer_lag_status": consumer.get("lag_status"),
                    "consumer_lag": consumer.get("consumer_lag"),
                    "consumer_dead_letter_total": consumer.get("dead_letter_total"),
                    "consumer_processed_total": consumer.get("processed_total"),
                    "consumer_assigned_partitions": consumer.get("assigned_partitions"),
                    "consumer_lag_sampled_at": consumer.get("lag_sampled_at"),
                }
            )
        return {"status": status, "latency_ms": latency_ms, "detail": None, "metrics": metrics}
    except httpx.TimeoutException:
        return {"status": "unavailable", "latency_ms": None, "detail": "Probe timed out"}
    except httpx.RequestError:
        return {"status": "unavailable", "latency_ms": None, "detail": "Service unreachable"}


async def probe_tcp(bootstrap_servers: str, timeout_seconds: float = 1.5) -> dict:
    endpoint = bootstrap_servers.split(",", 1)[0].strip()
    started = perf_counter()
    try:
        parsed = urlsplit(f"//{endpoint}")
        if not parsed.hostname or not parsed.port:
            return {
                "status": "unavailable",
                "latency_ms": None,
                "detail": "Invalid broker endpoint",
            }
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(parsed.hostname, parsed.port), timeout=timeout_seconds
        )
        writer.close()
        await writer.wait_closed()
        return {
            "status": "ok",
            "latency_ms": round((perf_counter() - started) * 1000),
            "detail": "TCP endpoint reachable",
        }
    except (TimeoutError, OSError, ValueError):
        return {
            "status": "unavailable",
            "latency_ms": None,
            "detail": "Broker endpoint unreachable",
        }


async def probe_kafka_dlq(bootstrap_servers: str, timeout_seconds: float = 2.0) -> dict:
    """Check Kafka protocol access and count records retained in the consumer DLQ topic.

    This is a broker-level retained-record count, not an unresolved-work count: the
    operator replay tool intentionally preserves the original DLQ record.
    """
    from aiokafka import AIOKafkaConsumer
    from aiokafka.errors import KafkaError
    from aiokafka.structs import TopicPartition

    started = perf_counter()
    consumer = AIOKafkaConsumer(
        bootstrap_servers=bootstrap_servers,
        enable_auto_commit=False,
        request_timeout_ms=max(500, int(timeout_seconds * 1000)),
        client_id="udpt-observability-probe",
    )
    consumer_started = False
    try:
        async with asyncio.timeout(timeout_seconds):
            await consumer.start()
            consumer_started = True
            partition_ids = consumer.partitions_for_topic(DOMAIN_EVENTS_DLQ_TOPIC)
            if not partition_ids:
                return {
                    "status": "degraded",
                    "latency_ms": round((perf_counter() - started) * 1000),
                    "detail": "Consumer DLQ topic metadata unavailable",
                    "dlq_retained_records": None,
                }
            partitions = {
                TopicPartition(DOMAIN_EVENTS_DLQ_TOPIC, partition_id)
                for partition_id in partition_ids
            }
            beginnings = await consumer.beginning_offsets(partitions)
            endings = await consumer.end_offsets(partitions)
            retained_records = sum(
                max(0, endings[partition] - beginnings[partition]) for partition in partitions
            )
        return {
            "status": "ok",
            "latency_ms": round((perf_counter() - started) * 1000),
            "detail": "Kafka metadata available",
            "dlq_retained_records": retained_records,
        }
    except (TimeoutError, OSError, KafkaError):
        return {
            "status": "unavailable",
            "latency_ms": None,
            "detail": "Kafka protocol probe failed",
            "dlq_retained_records": None,
        }
    finally:
        if consumer_started:
            with suppress(TimeoutError, KafkaError, OSError):
                await asyncio.wait_for(consumer.stop(), timeout=0.5)


def combine_status(health: dict, outbox: dict | None = None) -> str:
    if health["status"] == "unavailable":
        return "unavailable"
    if health["status"] != "ok" or (outbox is not None and outbox["status"] != "ok"):
        return "degraded"
    return "ok"
