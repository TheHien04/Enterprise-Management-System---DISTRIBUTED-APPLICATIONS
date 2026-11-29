import pytest
from udpt_common.audit_helper import (
    _serialize_state,
    bind_audit_outbox,
    log_audit,
    reset_audit_outbox,
)


def test_audit_state_is_sent_as_json_object():
    assert _serialize_state({"status": "ACTIVE"}) == {"status": "ACTIVE"}
    assert _serialize_state("ACTIVE") == {"value": "ACTIVE"}
    assert _serialize_state(None) is None


@pytest.mark.asyncio
async def test_log_audit_enqueues_inside_bound_transaction():
    class OutboxEvent:
        def __init__(self, **values):
            self.__dict__.update(values)

    class Session:
        events: list[OutboxEvent]

        def __init__(self):
            self.events = []

        def add(self, event):
            self.events.append(event)

    session = Session()
    token = bind_audit_outbox(session, OutboxEvent)
    try:
        await log_audit(
            service_name="contract-service",
            entity_type="CONTRACT",
            entity_id="contract-1",
            action="CREATE",
            actor_id="sale01",
            after_state="DRAFT",
        )
    finally:
        reset_audit_outbox(token)

    assert len(session.events) == 1
    assert session.events[0].event_type == "AUDIT_LOG_CREATED"
    assert session.events[0].payload["actor_id"] == "sale01"
    assert session.events[0].payload["after_state"] == {"value": "DRAFT"}


@pytest.mark.asyncio
async def test_log_audit_requires_transactional_context():
    with pytest.raises(RuntimeError, match="transaction-bound outbox"):
        await log_audit(
            service_name="contract-service",
            entity_type="CONTRACT",
            entity_id="contract-1",
            action="CREATE",
            actor_id="sale01",
        )
