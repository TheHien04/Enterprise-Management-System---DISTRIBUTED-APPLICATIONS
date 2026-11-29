"""Stable event identifiers for retry-safe asynchronous side effects."""

from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5


def stable_source_event_id(event_type: str, entity_id: str, occurrence: str) -> str:
    """Return the same UUID for retries of one logical event occurrence."""
    return str(uuid5(NAMESPACE_URL, f"udpt:{event_type}:{entity_id}:{occurrence}"))
