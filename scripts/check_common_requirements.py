#!/usr/bin/env python3
"""Ensure the pip requirements input matches the shared package metadata."""

from __future__ import annotations

import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
metadata_path = root / "backend/libs/udpt_common/pyproject.toml"
requirements_path = root / "backend/libs/udpt_common/requirements.txt"

metadata_text = metadata_path.read_text(encoding="utf-8")
project_section = re.search(r"(?ms)^\[project\]\s*(.*?)(?=^\[|\Z)", metadata_text)
if project_section is None:
    raise SystemExit("Shared package pyproject.toml has no [project] section")
dependencies = re.search(
    r"(?ms)^\s*dependencies\s*=\s*\[(.*?)^\s*\]",
    project_section.group(1),
)
if dependencies is None:
    raise SystemExit("Shared package pyproject.toml has no dependencies list")
expected = set(re.findall(r"""["']([^"']+)["']""", dependencies.group(1)))
actual = {
    line.partition("#")[0].strip()
    for line in requirements_path.read_text(encoding="utf-8").splitlines()
    if line.partition("#")[0].strip()
}

if actual != expected:
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    print(
        f"Shared dependency list mismatch: missing={missing!r}, unexpected={unexpected!r}",
        file=sys.stderr,
    )
    raise SystemExit(1)

print(f"Shared dependency metadata matches ({len(expected)} requirements)")
