import asyncio
from datetime import UTC, datetime

import httpx
import redis.asyncio as redis
from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.core.deps import get_current_user
from app.services.observability import (
    combine_status,
    has_observability_access,
    probe_http,
    probe_kafka_dlq,
)

router = APIRouter(prefix="/observability", tags=["Observability"])

SERVICE_TARGETS = (
    ("contract-service", "Contract Service", "domain", settings.contract_service_url, True),
    ("pricing-service", "Pricing Service", "domain", settings.pricing_service_url, True),
    ("operation-service", "Operations Service", "domain", settings.operation_service_url, True),
    ("billing-service", "Billing Service", "domain", settings.billing_service_url, True),
    ("workflow-service", "Workflow Service", "domain", settings.workflow_service_url, True),
    ("esign-service", "E-sign Service", "domain", settings.esign_service_url, True),
    ("audit-service", "Audit Service", "consumer", settings.audit_service_url, False),
    (
        "notification-service",
        "Notification Service",
        "consumer",
        settings.notification_service_url,
        False,
    ),
)


async def _probe_service(client: httpx.AsyncClient, target: tuple) -> dict:
    component_id, name, group, base_url, has_outbox = target
    health_task = probe_http(client, f"{base_url.rstrip('/')}/health")
    outbox_task = (
        probe_http(client, f"{base_url.rstrip('/')}/health/outbox")
        if has_outbox
        else asyncio.sleep(0, result=None)
    )
    health, outbox_probe = await asyncio.gather(health_task, outbox_task)
    outbox = None
    if outbox_probe is not None:
        metrics = outbox_probe.get("metrics", {})
        outbox = {
            "status": outbox_probe["status"],
            "latency_ms": outbox_probe["latency_ms"],
            "pending": metrics.get("pending_outbox_events"),
            "dead_letters": metrics.get("dead_letter_events"),
            "oldest_pending_age_seconds": metrics.get("oldest_pending_age_seconds"),
            "workflow_callbacks_pending": metrics.get("pending_workflow_callbacks"),
            "workflow_callbacks_dead_letters": metrics.get("dead_letter_workflow_callbacks"),
            "workflow_callbacks_oldest_age_seconds": metrics.get(
                "oldest_workflow_callback_age_seconds"
            ),
            "detail": outbox_probe.get("detail"),
        }
    health_metrics = health.get("metrics", {})
    consumer = None
    if "consumer_status" in health_metrics:
        consumer = {
            "status": health_metrics.get("consumer_status"),
            "lag_status": health_metrics.get("consumer_lag_status"),
            "lag": health_metrics.get("consumer_lag"),
            "dead_letters": health_metrics.get("consumer_dead_letter_total"),
            "processed": health_metrics.get("consumer_processed_total"),
            "assigned_partitions": health_metrics.get("consumer_assigned_partitions"),
            "lag_sampled_at": health_metrics.get("consumer_lag_sampled_at"),
        }
    status = combine_status(health, outbox_probe)
    if (
        consumer
        and (consumer["status"] == "degraded" or consumer["lag_status"] == "degraded")
        and status == "ok"
    ):
        status = "degraded"
    return {
        "id": component_id,
        "name": name,
        "group": group,
        "status": status,
        "latency_ms": health["latency_ms"],
        "detail": health.get("detail"),
        "outbox": outbox,
        "consumer": consumer,
    }


async def _probe_redis() -> dict:
    client = redis.from_url(settings.redis_url, decode_responses=True)
    try:
        started = asyncio.get_running_loop().time()
        await asyncio.wait_for(client.ping(), timeout=1.5)
        return {
            "id": "redis",
            "name": "Redis",
            "group": "infrastructure",
            "status": "ok",
            "latency_ms": round((asyncio.get_running_loop().time() - started) * 1000),
            "detail": "PING acknowledged",
            "outbox": None,
        }
    except (TimeoutError, redis.RedisError, OSError):
        return {
            "id": "redis",
            "name": "Redis",
            "group": "infrastructure",
            "status": "unavailable",
            "latency_ms": None,
            "detail": "Redis probe failed",
            "outbox": None,
        }
    finally:
        await client.aclose()


@router.get("/overview")
async def observability_overview(user: dict = Depends(get_current_user)):
    if not has_observability_access(user):
        raise HTTPException(status_code=403, detail="Director or admin access required")

    probe_started = asyncio.get_running_loop().time()
    async with httpx.AsyncClient(timeout=httpx.Timeout(2.0, connect=1.0)) as client:
        service_results, redis_result, kafka_result = await asyncio.gather(
            asyncio.gather(*(_probe_service(client, target) for target in SERVICE_TARGETS)),
            _probe_redis(),
            probe_kafka_dlq(settings.kafka_bootstrap_servers),
        )
    snapshot_latency = round((asyncio.get_running_loop().time() - probe_started) * 1000)

    components = [
        {
            "id": "api-gateway",
            "name": "API Gateway",
            "group": "edge",
            "status": "ok",
            "latency_ms": snapshot_latency,
            "detail": "Snapshot generation time at the API gateway",
            "outbox": None,
        },
        *service_results,
        redis_result,
        {
            "id": "kafka",
            "name": "Kafka Broker",
            "group": "infrastructure",
            "status": kafka_result["status"],
            "latency_ms": kafka_result["latency_ms"],
            "detail": kafka_result["detail"],
            "outbox": None,
            "consumer": None,
            "dlq_retained_records": kafka_result["dlq_retained_records"],
        },
    ]
    outboxes = [component["outbox"] for component in components if component["outbox"] is not None]
    consumer_components = [
        component for component in components if component["group"] == "consumer"
    ]
    reporting_outboxes = [outbox for outbox in outboxes if outbox["pending"] is not None]
    reporting_consumers = [
        component["consumer"]
        for component in consumer_components
        if component["consumer"]
        and component["consumer"]["status"] == "running"
        and component["consumer"]["lag_status"] == "ok"
        and component["consumer"]["lag"] is not None
    ]
    reporting_dlq_consumers = [
        component["consumer"]
        for component in consumer_components
        if component["consumer"] and component["consumer"]["status"] == "running"
    ]
    pending_events = sum(outbox["pending"] or 0 for outbox in reporting_outboxes)
    dead_letters = sum(outbox["dead_letters"] or 0 for outbox in reporting_outboxes)
    consumer_lag_complete = (
        bool(consumer_components)
        and len(reporting_consumers) == len(consumer_components)
        and all(consumer["lag"] is not None for consumer in reporting_consumers)
    )
    consumer_dlq_complete = (
        bool(consumer_components)
        and len(reporting_dlq_consumers) == len(consumer_components)
        and all(consumer["dead_letters"] is not None for consumer in reporting_dlq_consumers)
    )
    consumer_lag = (
        sum(consumer["lag"] or 0 for consumer in reporting_consumers)
        if consumer_lag_complete
        else None
    )
    consumer_dead_letters = (
        sum(consumer["dead_letters"] or 0 for consumer in reporting_dlq_consumers)
        if consumer_dlq_complete
        else None
    )
    healthy_components = sum(component["status"] == "ok" for component in components)
    data = {
        "sampled_at": datetime.now(UTC).isoformat(),
        "overall_status": "ok" if healthy_components == len(components) else "degraded",
        "components": components,
        "summary": {
            "healthy_components": healthy_components,
            "total_components": len(components),
            "pending_outbox_events": pending_events,
            "dead_letter_events": dead_letters,
            "outbox_sources_reporting": len(reporting_outboxes),
            "outbox_sources_total": len(outboxes),
            "consumer_lag": consumer_lag,
            "consumer_lag_sources_reporting": len(reporting_consumers),
            "consumer_lag_sources_total": len(consumer_components),
            "consumer_dead_letter_events": consumer_dead_letters,
            "consumer_dlq_retained_records": kafka_result["dlq_retained_records"],
        },
    }
    return {"success": True, "data": data}
