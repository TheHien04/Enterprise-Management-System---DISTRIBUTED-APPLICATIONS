#!/usr/bin/env python3
"""Normalize UNECE UN/LOCODE into the logistics location reference table."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "2025-1"
SOURCE_URL = (
    "https://opensource.unicc.org/un/unece/uncefact/vocab-locode/"
    "-/jobs/artifacts/2025-1/download?job=package-release"
)
SOURCE_PAGE = "https://unlocode.unece.org/publications/"
SOURCE_LICENSE = "Unconfirmed; see data/README.md"
SOURCE_FILES = (
    "release/csv/UNLOCODE CodeListPart1.csv",
    "release/csv/UNLOCODE CodeListPart2.csv",
    "release/csv/UNLOCODE CodeListPart3.csv",
)
ALLOWED_STATUSES = {"AA", "AC", "AF", "AI", "AM", "AQ", "AS", "RL", "RN"}
TRANSPORT_FUNCTIONS = {"1", "2", "3", "4", "6", "8"}
COORDINATE_PATTERN = re.compile(r"^(\d{2})(\d{2})([NS]) (\d{3})(\d{2})([EW])$")
FIELDS = (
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
)


def parse_coordinates(value: str) -> tuple[float | None, float | None]:
    """Convert UNECE's degrees/minutes/hemisphere representation to decimal degrees."""
    match = COORDINATE_PATTERN.fullmatch(value.strip())
    if not match:
        return None, None
    lat_deg, lat_min, lat_hemi, lon_deg, lon_min, lon_hemi = match.groups()
    latitude = int(lat_deg) + int(lat_min) / 60
    longitude = int(lon_deg) + int(lon_min) / 60
    if (
        int(lat_min) >= 60
        or int(lon_min) >= 60
        or int(lat_deg) > 90
        or int(lon_deg) > 180
        or (int(lat_deg) == 90 and int(lat_min) != 0)
        or (int(lon_deg) == 180 and int(lon_min) != 0)
    ):
        return None, None
    if lat_hemi == "S":
        latitude *= -1
    if lon_hemi == "W":
        longitude *= -1
    return round(latitude, 6), round(longitude, 6)


def normalize_row(row: list[str], country_name: str) -> dict[str, str] | None:
    if len(row) != 12:
        raise ValueError(f"Expected 12 UN/LOCODE columns, received {len(row)}")
    (
        change,
        country_code,
        location_code,
        name,
        name_ascii,
        subdivision,
        functions,
        status,
        updated_ym,
        iata,
        coordinates,
        _,
    ) = row
    country_code = country_code.strip().upper()
    location_code = location_code.strip().upper()
    functions = functions.strip().upper()
    status = status.strip().upper()
    code = country_code + location_code

    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{3}", code):
        return None
    if status not in ALLOWED_STATUSES:
        return None
    if not TRANSPORT_FUNCTIONS.intersection(functions):
        return None

    latitude, longitude = parse_coordinates(coordinates)
    return {
        "code": code,
        "country_code": country_code,
        "country_name": country_name.strip(),
        "location_code": location_code,
        "name": name.strip(),
        "name_ascii": name_ascii.strip(),
        "subdivision": subdivision.strip(),
        "functions": functions,
        "status": status,
        "change_indicator": change.strip(),
        "updated_ym": updated_ym.strip(),
        "iata_code": iata.strip(),
        "alternate_names": "",
        "coordinates_raw": coordinates.strip(),
        "latitude": "" if latitude is None else str(latitude),
        "longitude": "" if longitude is None else str(longitude),
        "source_release": RELEASE,
    }


def _date_key(value: str) -> int:
    if not re.fullmatch(r"\d{4}", value):
        return 0
    year, month = int(value[:2]), int(value[2:])
    year += 1900 if year >= 80 else 2000
    return year * 100 + month


def _merge_duplicate_codes(records: list[dict[str, str]]) -> dict[str, str]:
    """Collapse transitional aliases to one code while retaining alternate names."""
    status_priority = {
        "AM": 9,
        "AA": 8,
        "AC": 7,
        "AF": 6,
        "AS": 5,
        "AI": 4,
        "AQ": 3,
        "RL": 2,
        "RN": 1,
    }
    ordered = sorted(
        records,
        key=lambda record: (
            _date_key(record["updated_ym"]),
            status_priority.get(record["status"], 0),
            bool(record["change_indicator"]),
            record["name"],
        ),
    )
    preferred = dict(ordered[-1])
    all_names = sorted({record["name"] for record in ordered if record["name"]})
    preferred["alternate_names"] = " | ".join(
        name for name in all_names if name != preferred["name"]
    )
    preferred["functions"] = "".join(
        next(
            (
                record["functions"][index]
                for record in reversed(ordered)
                if record["functions"][index] != "-"
            ),
            "-",
        )
        for index in range(8)
    )
    for field in ("coordinates_raw", "latitude", "longitude", "iata_code", "subdivision"):
        if not preferred[field]:
            preferred[field] = next(
                (record[field] for record in reversed(ordered) if record[field]), ""
            )
    return preferred


def normalize_archive(archive_path: Path) -> list[dict[str, str]]:
    by_code: dict[str, list[dict[str, str]]] = {}
    with ZipFile(archive_path) as archive:
        for member in SOURCE_FILES:
            country_names: dict[str, str] = {}
            with archive.open(member) as stream:
                for line_number, row in enumerate(
                    csv.reader(line.decode("utf-8-sig") for line in stream), start=1
                ):
                    if len(row) != 12:
                        raise ValueError(
                            f"{member}:{line_number}: expected 12 columns, got {len(row)}"
                        )
                    country_code, location_code, name = (
                        row[1].strip().upper(),
                        row[2].strip(),
                        row[3].strip(),
                    )
                    if not location_code:
                        if name.startswith("."):
                            country_names[country_code] = name[1:].strip()
                        continue
                    country_name = country_names.get(country_code)
                    if not country_name:
                        raise ValueError(
                            f"{member}:{line_number}: missing country header for {country_code}"
                        )
                    record = normalize_row(row, country_name)
                    if record is None:
                        continue
                    by_code.setdefault(record["code"], []).append(record)
    return [_merge_duplicate_codes(by_code[code]) for code in sorted(by_code)]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metadata_path(path: Path) -> str:
    """Return a portable path without leaking an external absolute directory."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return resolved.name


def prepare(source: Path, output: Path, metadata_path: Path) -> dict[str, object]:
    source = source.resolve()
    output = output.resolve()
    metadata_path = metadata_path.resolve()
    if output == metadata_path or source in {output, metadata_path}:
        raise ValueError("Source, processed output, and metadata must use different files")

    records = normalize_archive(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)

    status_counts = Counter(record["status"] for record in records)
    country_counts = Counter(record["country_code"] for record in records)
    metadata: dict[str, object] = {
        "dataset": "UN/LOCODE logistics locations",
        "release": RELEASE,
        "release_type": "official production release",
        "source_page": SOURCE_PAGE,
        "source_download": SOURCE_URL,
        "source_license": SOURCE_LICENSE,
        "source_archive": _metadata_path(source),
        "source_sha256": sha256(source),
        "processed_file": _metadata_path(output),
        "processed_sha256": sha256(output),
        "record_count": len(records),
        "country_count": len(country_counts),
        "status_counts": dict(sorted(status_counts.items())),
        "transport_functions_included": sorted(TRANSPORT_FUNCTIONS),
        "included_statuses": sorted(ALLOWED_STATUSES),
        "excluded_statuses": ["", "QQ", "RQ", "UR", "XX"],
        "coordinate_transform": "UNECE ddmmN dddmmE to signed decimal degrees; invalid coordinates left blank",
        "attribution": "UN/LOCODE © UNECE / UN/CEFACT, release 2025-1; adapted for coursework; no endorsement implied",
    }
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/raw/unlocode_2025-1.zip")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "data/processed/logistics_locations.csv"
    )
    parser.add_argument(
        "--metadata", type=Path, default=ROOT / "data/processed/logistics_locations.metadata.json"
    )
    args = parser.parse_args()
    metadata = prepare(args.source, args.output, args.metadata)
    print(f"Prepared {metadata['record_count']} logistics locations in {args.output}")


if __name__ == "__main__":
    main()
