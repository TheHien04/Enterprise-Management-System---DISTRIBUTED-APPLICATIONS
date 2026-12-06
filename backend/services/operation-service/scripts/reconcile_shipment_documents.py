#!/usr/bin/env python3
"""Dry-run-first reconciliation of shipment document objects against PostgreSQL metadata."""

import argparse
import asyncio
from datetime import UTC, datetime, timedelta


def orphan_candidates(objects, referenced_keys: set[str], cutoff: datetime) -> list[str]:
    return sorted(
        obj.object_name
        for obj in objects
        if obj.object_name not in referenced_keys
        and obj.last_modified is not None
        and obj.last_modified < cutoff
    )


async def reconcile(*, apply: bool, grace_hours: int) -> int:
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models.entities import ShipmentDocument
    from sqlalchemy import select
    from udpt_common.storage import get_minio_client

    cutoff = datetime.now(UTC) - timedelta(hours=grace_hours)
    async with SessionLocal() as session:
        result = await session.scalars(select(ShipmentDocument.object_key))
        referenced_keys = set(result)

    client = get_minio_client(
        settings.minio_endpoint,
        settings.minio_access_key,
        settings.minio_secret_key,
        settings.minio_secure,
    )
    bucket = settings.shipment_documents_bucket
    if not client.bucket_exists(bucket):
        print(f"Bucket {bucket!r} does not exist; no objects checked.")
        return 0

    objects = client.list_objects(bucket, recursive=True)
    candidates = orphan_candidates(objects, referenced_keys, cutoff)
    action = "would delete" if not apply else "deleting"
    print(
        f"Found {len(candidates)} unreferenced object(s) older than {grace_hours}h "
        f"in {bucket!r}; {action}."
    )
    for object_name in candidates:
        print(object_name)
        if apply:
            client.remove_object(bucket, object_name)
    if not apply and candidates:
        print("Review this list, then rerun with --apply to remove these objects.")
    return len(candidates)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="delete eligible unreferenced objects (default is dry run)",
    )
    parser.add_argument(
        "--grace-hours",
        type=int,
        default=48,
        help="minimum object age before cleanup (must be at least 24 hours)",
    )
    args = parser.parse_args()
    if args.grace_hours < 24:
        parser.error("--grace-hours must be at least 24")

    async def run_and_dispose() -> None:
        from app.db.session import engine

        try:
            await reconcile(apply=args.apply, grace_hours=args.grace_hours)
        finally:
            await engine.dispose()

    asyncio.run(run_and_dispose())


if __name__ == "__main__":
    main()
