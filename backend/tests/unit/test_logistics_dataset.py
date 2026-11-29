import csv
import json
import zipfile
from pathlib import Path

import pytest

from scripts.prepare_logistics_data import (
    SOURCE_FILES,
    _merge_duplicate_codes,
    normalize_row,
    parse_coordinates,
    prepare,
)

ROOT = Path(__file__).resolve().parents[3]


def test_parse_coordinates_valid_and_rejects_out_of_range_values():
    assert parse_coordinates("1045N 10640E") == (10.75, 106.666667)
    assert parse_coordinates("1230S 04530W") == (-12.5, -45.5)
    assert parse_coordinates("9001N 00000E") == (None, None)
    assert parse_coordinates("9100N 00000E") == (None, None)
    assert parse_coordinates("1045N 10660E") == (None, None)


def test_normalizer_keeps_transport_locations_and_excludes_unapproved_requests():
    approved = [
        "",
        "VN",
        "SGN",
        "Ho Chi Minh City",
        "Ho Chi Minh City",
        "",
        "1-3-----",
        "AI",
        "2401",
        "SGN",
        "1045N 10640E",
        "",
    ]
    removed = ["", "VN", "ZZZ", "Removed", "Removed", "", "1-------", "XX", "2401", "", "", ""]
    no_transport = ["", "VN", "ZZZ", "Other", "Other", "", "--------", "AA", "2401", "", "", ""]
    assert normalize_row(approved, "Viet Nam")["code"] == "VNSGN"
    assert normalize_row(removed, "Viet Nam") is None
    assert normalize_row(no_transport, "Viet Nam") is None


def test_duplicate_locodes_merge_names_and_transport_functions():
    base = {
        "code": "VNSGN",
        "name": "Saigon",
        "updated_ym": "2301",
        "status": "AI",
        "change_indicator": "",
        "functions": "1-------",
        "coordinates_raw": "",
        "latitude": "",
        "longitude": "",
        "iata_code": "",
        "subdivision": "",
    }
    newer = {**base, "name": "Ho Chi Minh City", "updated_ym": "2501", "functions": "--3-----"}
    merged = _merge_duplicate_codes([base, newer])
    assert merged["name"] == "Ho Chi Minh City"
    assert merged["alternate_names"] == "Saigon"
    assert merged["functions"].startswith("1-3")


def test_prepared_dataset_matches_metadata_and_contains_known_vietnam_locations():
    metadata = json.loads((ROOT / "data/processed/logistics_locations.metadata.json").read_text())
    path = ROOT / "data/processed/logistics_locations.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    codes = {row["code"] for row in rows}
    assert len(rows) == metadata["record_count"] > 100_000
    assert metadata["source_license"] == "Unconfirmed; see data/README.md"
    assert len(codes) == len(rows)
    assert {"VNSGN", "VNHPH", "VNDAD", "VNCMT"}.issubset(codes)
    assert all(row["country_code"] and len(row["code"]) == 5 for row in rows)
    assert all(row["source_release"] == "2025-1" for row in rows)


def test_prepare_accepts_external_paths_and_keeps_metadata_portable(tmp_path):
    source = tmp_path / "source.zip"
    with zipfile.ZipFile(source, "w") as archive:
        for index, member in enumerate(SOURCE_FILES):
            location = ("SGN", "HPH", "DAD")[index]
            lines = [
                ",VN,,.Viet Nam,,,,,,,,",
                f",VN,{location},{location},,{index + 1},1-------,AA,2501,,1045N 10640E,",
            ]
            archive.writestr(member, "\n".join(lines) + "\n")

    output = tmp_path / "normalized.csv"
    metadata_path = tmp_path / "metadata.json"
    metadata = prepare(source, output, metadata_path)

    assert metadata["record_count"] == 3
    assert metadata["source_archive"] == source.name
    assert metadata["processed_file"] == output.name
    with output.open(encoding="utf-8", newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 3


def test_prepare_refuses_to_overwrite_source_or_metadata(tmp_path):
    source = tmp_path / "source.zip"
    source.write_bytes(b"preserve")

    with pytest.raises(ValueError, match="different files"):
        prepare(source, source, tmp_path / "metadata.json")

    assert source.read_bytes() == b"preserve"
