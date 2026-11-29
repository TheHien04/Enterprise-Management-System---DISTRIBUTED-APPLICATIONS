#!/usr/bin/env python3
"""Requeue one dead-lettered outbox event after an operator has reviewed it."""

from __future__ import annotations

import argparse
import asyncio
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def replay(database_url: str, event_id: str) -> bool:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            result = await connection.execute(
                text(
                    "UPDATE outbox_events "
                    "SET status = 'PENDING', retry_count = 0, next_attempt_at = NOW(), last_error = NULL "
                    "WHERE id = :event_id AND status = 'DEAD_LETTER' "
                    "RETURNING id"
                ),
                {"event_id": event_id},
            )
            return result.scalar_one_or_none() is not None
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("event_id", help="UUID of the dead-lettered outbox event")
    args = parser.parse_args()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        parser.error("DATABASE_URL must point to the service database containing the event")
    if not asyncio.run(replay(database_url, args.event_id)):
        parser.error("No DEAD_LETTER event with that ID was found; nothing was changed")
    print(f"Requeued outbox event {args.event_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
