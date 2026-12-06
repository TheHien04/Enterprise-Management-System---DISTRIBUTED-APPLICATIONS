#!/usr/bin/env python3
"""Inspect or explicitly replay one consumer dead-letter record."""

from __future__ import annotations

import argparse
import asyncio
import json
import os


def decode_dead_letter_record(raw: bytes | None, *, partition: int, offset: int) -> dict:
    try:
        record = json.loads(raw.decode("utf-8"))
    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Cannot inspect malformed DLQ JSON at partition={partition} offset={offset}"
        ) from exc
    if not isinstance(record, dict):
        raise ValueError(
            f"DLQ record is not a JSON object at partition={partition} offset={offset}"
        )
    return record


async def find_dead_letter(bootstrap_servers: str, dead_letter_id: str) -> dict | None:
    from aiokafka import AIOKafkaConsumer, TopicPartition
    from udpt_common.kafka_events import DOMAIN_EVENTS_DLQ_TOPIC

    consumer = AIOKafkaConsumer(
        bootstrap_servers=bootstrap_servers,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        partitions = await consumer.partitions_for_topic(DOMAIN_EVENTS_DLQ_TOPIC)
        if not partitions:
            return None
        assigned = [TopicPartition(DOMAIN_EVENTS_DLQ_TOPIC, partition) for partition in partitions]
        consumer.assign(assigned)
        starts = await consumer.beginning_offsets(assigned)
        ends = await consumer.end_offsets(assigned)
        for partition in assigned:
            consumer.seek(partition, starts[partition])

        while True:
            unfinished = [
                partition
                for partition in assigned
                if await consumer.position(partition) < ends[partition]
            ]
            if not unfinished:
                return None
            records = await consumer.getmany(*unfinished, timeout_ms=1000, max_records=500)
            for messages in records.values():
                for message in messages:
                    record = decode_dead_letter_record(
                        message.value, partition=message.partition, offset=message.offset
                    )
                    if record.get("dead_letter_id") == dead_letter_id:
                        return record
    finally:
        await consumer.stop()


async def replay_record(bootstrap_servers: str, record: dict) -> None:
    from udpt_common.kafka_events import (
        DOMAIN_EVENTS_TOPIC,
        create_event_producer,
        event_partition_key,
    )

    event = record.get("event")
    if not isinstance(event, dict):
        raise ValueError("DLQ record does not contain an event object")
    event_id = event.get("event_id")
    event_type = event.get("event_type")
    payload = event.get("payload")
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 36:
        raise ValueError(
            "DLQ event has no valid event_id; refusing replay because consumers cannot deduplicate it"
        )
    if (
        not isinstance(event_type, str)
        or not event_type.strip()
        or len(event_type) > 64
        or not isinstance(payload, dict)
    ):
        raise ValueError("DLQ event envelope is malformed; refusing replay")

    producer = create_event_producer(bootstrap_servers)
    await producer.start()
    try:
        await producer.send_and_wait(
            DOMAIN_EVENTS_TOPIC,
            event,
            key=event_partition_key(payload, event.get("event_id")),
        )
    finally:
        await producer.stop()


async def run(bootstrap_servers: str, dead_letter_id: str, apply: bool) -> int:
    record = await find_dead_letter(bootstrap_servers, dead_letter_id)
    if record is None:
        print("No matching consumer DLQ record was found.")
        return 1

    event = record.get("event") if isinstance(record.get("event"), dict) else {}
    print(
        json.dumps(
            {
                "dead_letter_id": record.get("dead_letter_id"),
                "consumer_group": record.get("consumer_group"),
                "source": record.get("source"),
                "event_id": event.get("event_id"),
                "event_type": event.get("event_type"),
                "failure": record.get("failure"),
                "mode": "replay" if apply else "inspect only",
            },
            indent=2,
        )
    )
    if apply:
        await replay_record(bootstrap_servers, record)
        print(
            "Replayed one event. Consumers may see the same event again and deduplicate by event ID."
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dead_letter_id", help="deterministic dead_letter_id from the DLQ record")
    parser.add_argument(
        "--bootstrap-servers",
        default=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
        help="Kafka bootstrap servers (defaults to KAFKA_BOOTSTRAP_SERVERS or kafka:9092)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="publish the original event back to the domain topic; omit to inspect only",
    )
    args = parser.parse_args()
    return asyncio.run(run(args.bootstrap_servers, args.dead_letter_id, args.apply))


if __name__ == "__main__":
    raise SystemExit(main())
