import csv
import hashlib
import json
from pathlib import Path

from sqlalchemy import or_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.entities import LogisticsDatasetVersion, LogisticsLocation

IMPORT_BATCH_SIZE = 1_000
CSV_FIELDS = {
    "code",
    "country_code",
    "country_name",
    "location_code",
    "name",
    "name_ascii",
    "subdivision",
    "functions",
    "status",
    "change_indicator",
    "updated_ym",
    "iata_code",
    "alternate_names",
    "coordinates_raw",
    "latitude",
    "longitude",
    "source_release",
}


def _record(row: dict[str, str]) -> dict:
    return {
        "code": row["code"],
        "country_code": row["country_code"],
        "country_name": row["country_name"],
        "location_code": row["location_code"],
        "name": row["name"],
        "name_ascii": row["name_ascii"],
        "subdivision": row["subdivision"],
        "functions": row["functions"],
        "status": row["status"],
        "change_indicator": row["change_indicator"],
        "updated_ym": row["updated_ym"],
        "iata_code": row["iata_code"],
        "alternate_names": row["alternate_names"],
        "coordinates_raw": row["coordinates_raw"],
        "latitude": float(row["latitude"]) if row["latitude"] else None,
        "longitude": float(row["longitude"]) if row["longitude"] else None,
        "source_release": row["source_release"],
    }


async def _upsert_batch(session: AsyncSession, batch: list[dict]) -> None:
    if not batch:
        return
    statement = insert(LogisticsLocation).values(batch)
    excluded = statement.excluded
    update_fields = {field: getattr(excluded, field) for field in CSV_FIELDS - {"code"}}
    changed = or_(
        *[
            getattr(LogisticsLocation, field).is_distinct_from(getattr(excluded, field))
            for field in update_fields
        ]
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[LogisticsLocation.code],
            set_=update_fields,
            where=changed,
        )
    )


async def import_logistics_locations(session: AsyncSession, path: Path | None = None) -> int:
    """Import the pinned UN/LOCODE file once per content hash in bounded batches."""
    csv_path = path or Path(settings.logistics_locations_file)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Logistics location dataset is missing: {csv_path}")

    metadata_path = csv_path.with_suffix(".metadata.json")
    metadata = (
        json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
    )
    digest = hashlib.sha256()
    with csv_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    processed_sha256 = digest.hexdigest()
    expected_digest = metadata.get("processed_sha256")
    if expected_digest and processed_sha256 != expected_digest:
        raise ValueError("Logistics location CSV does not match its published metadata checksum")

    record_count = metadata.get("record_count")
    source_release = metadata.get("release", "unknown")
    current = await session.get(LogisticsDatasetVersion, 1)
    if current and current.processed_sha256 == processed_sha256:
        return 0

    imported = 0
    batch: list[dict] = []
    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not CSV_FIELDS.issubset(reader.fieldnames):
            raise ValueError("Logistics location CSV has an unexpected schema")
        # Retain old codes for existing volume foreign keys, but prevent removed codes
        # from remaining selectable after a dataset refresh.
        await session.execute(update(LogisticsLocation).values(status="XX"))
        for row in reader:
            batch.append(_record(row))
            if len(batch) >= IMPORT_BATCH_SIZE:
                await _upsert_batch(session, batch)
                imported += len(batch)
                batch.clear()
        if batch:
            await _upsert_batch(session, batch)
            imported += len(batch)
    if record_count is not None and imported != record_count:
        raise ValueError(
            f"Logistics location row count mismatch: metadata={record_count}, imported={imported}"
        )
    version_insert = insert(LogisticsDatasetVersion).values(
        id=1,
        source_release=source_release,
        processed_sha256=processed_sha256,
        record_count=imported,
    )
    await session.execute(
        version_insert.on_conflict_do_update(
            index_elements=[LogisticsDatasetVersion.id],
            set_={
                "source_release": version_insert.excluded.source_release,
                "processed_sha256": version_insert.excluded.processed_sha256,
                "record_count": version_insert.excluded.record_count,
                "synchronized_at": version_insert.excluded.synchronized_at,
            },
        )
    )
    return imported
