"""Helpers that keep local integration tests convenient without hiding CI gaps."""

from __future__ import annotations

import os

import pytest


def skip_or_fail(reason: str) -> None:
    """Skip a missing integration precondition locally; fail when CI requires coverage."""
    required = os.getenv("UDPT_REQUIRE_INTEGRATION", "").strip().lower()
    if required in {"1", "true", "yes", "on"}:
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)
