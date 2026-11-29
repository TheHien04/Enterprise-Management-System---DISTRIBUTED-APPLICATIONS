import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW_PACKAGE = str(ROOT / "backend/services/workflow-service")
saved_app_modules = {
    name: module for name, module in sys.modules.items() if name == "app" or name.startswith("app.")
}
for name in saved_app_modules:
    del sys.modules[name]
sys.path.insert(0, WORKFLOW_PACKAGE)
try:
    relay = importlib.import_module("app.services.status_delivery_relay")
finally:
    for name in tuple(sys.modules):
        if name == "app" or name.startswith("app."):
            del sys.modules[name]
    sys.modules.update(saved_app_modules)
    sys.path.remove(WORKFLOW_PACKAGE)


class FakeSession:
    def __init__(self, row):
        self.row = row
        self.commit_count = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, model, row_id, *, with_for_update=False):
        assert model is relay.WorkflowStatusDelivery
        assert row_id == self.row.id
        assert with_for_update is True
        return self.row

    async def commit(self):
        self.commit_count += 1


def _delivery_row(**overrides):
    values = {
        "id": uuid4(),
        "status": "PROCESSING",
        "attempts": 1,
        "next_attempt_at": datetime(2026, 11, 29, tzinfo=UTC),
        "lease_expires_at": datetime(2026, 11, 29, tzinfo=UTC) + timedelta(seconds=45),
        "last_error_type": None,
        "delivered_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _job(row, attempts=None):
    return relay.DeliveryJob(
        id=row.id,
        document_type="BILLING_SHEET",
        document_id="sheet-1",
        workflow_status="APPROVED",
        attempts=attempts if attempts is not None else row.attempts,
    )


@pytest.mark.parametrize(
    ("attempt", "expected_seconds"),
    [(1, 2), (2, 4), (3, 8), (11, 2048), (12, 3600), (50, 3600)],
)
def test_workflow_callback_backoff_is_exponential_and_bounded(attempt, expected_seconds):
    assert relay.delivery_retry_delay(attempt) == expected_seconds


def test_workflow_delivery_schema_has_a_restricting_workflow_foreign_key():
    foreign_keys = relay.WorkflowStatusDelivery.__table__.c.workflow_id.foreign_keys

    assert len(foreign_keys) == 1
    foreign_key = next(iter(foreign_keys))
    assert str(foreign_key.target_fullname) == "workflow_instances.id"
    assert foreign_key.ondelete == "RESTRICT"


@pytest.mark.asyncio
async def test_successful_callback_marks_delivery_and_clears_error():
    row = _delivery_row(last_error_type="ConnectTimeout")
    session = FakeSession(row)
    completed_at = datetime(2026, 11, 29, 12, tzinfo=UTC)

    await relay._record_delivery_result(
        lambda: session, _job(row), delivered=True, now=completed_at
    )

    assert row.status == "DELIVERED"
    assert row.delivered_at == completed_at
    assert row.lease_expires_at is None
    assert row.last_error_type is None
    assert session.commit_count == 1


@pytest.mark.asyncio
async def test_failed_callback_is_retried_with_bounded_backoff():
    row = _delivery_row()
    session = FakeSession(row)
    failed_at = datetime(2026, 11, 29, 12, tzinfo=UTC)

    await relay._record_delivery_result(
        lambda: session,
        _job(row),
        delivered=False,
        error_type="ConnectTimeout",
        now=failed_at,
    )

    assert row.status == "PENDING"
    assert row.next_attempt_at == failed_at + timedelta(seconds=2)
    assert row.last_error_type == "ConnectTimeout"
    assert row.lease_expires_at is None


@pytest.mark.asyncio
async def test_callback_reaches_dead_letter_after_maximum_attempts():
    row = _delivery_row(attempts=relay.DELIVERY_MAX_ATTEMPTS)
    session = FakeSession(row)

    await relay._record_delivery_result(
        lambda: session,
        _job(row),
        delivered=False,
        error_type="HTTPStatusError",
    )

    assert row.status == "DEAD_LETTER"
    assert row.last_error_type == "HTTPStatusError"
    assert row.lease_expires_at is None
    assert session.commit_count == 1


@pytest.mark.asyncio
async def test_stale_worker_cannot_overwrite_a_newer_claim():
    row = _delivery_row(attempts=2)
    session = FakeSession(row)

    await relay._record_delivery_result(lambda: session, _job(row, attempts=1), delivered=True)

    assert row.status == "PROCESSING"
    assert row.delivered_at is None
    assert session.commit_count == 0
