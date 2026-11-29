"""Keep the documented acceptance scenarios aligned with executable tests."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

SCENARIO_ID = re.compile(r"\bSC-(\d+)\b")
ROOT = Path(__file__).resolve().parents[3]


def test_seed_scenarios_match_integration_test_inventory():
    scenarios = json.loads(
        (ROOT / "backend/tests/fixtures/scenarios.json").read_text(encoding="utf-8")
    )
    seeded_ids = [scenario["id"] for scenario in scenarios]

    module = ast.parse(
        (ROOT / "backend/tests/integration/test_scenarios.py").read_text(encoding="utf-8")
    )
    tested_ids = []
    for node in module.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith("test_sc"):
            docstring = ast.get_docstring(node) or ""
            match = SCENARIO_ID.search(docstring)
            assert match, f"{node.name} must identify its scenario ID in the docstring"
            tested_ids.append(f"SC-{match.group(1)}")

    assert len(seeded_ids) == len(set(seeded_ids)), "seed scenario IDs must be unique"
    assert len(tested_ids) == len(set(tested_ids)), "integration scenario IDs must be unique"
    assert set(seeded_ids) == set(tested_ids)
