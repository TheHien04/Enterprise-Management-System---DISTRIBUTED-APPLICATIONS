import logging
from contextvars import ContextVar, Token
from typing import Any

logger = logging.getLogger(__name__)
_audit_context: ContextVar[tuple[Any, type] | None] = ContextVar("audit_context", default=None)


def bind_audit_outbox(session: Any, outbox_model: type) -> Token:
    """Bind the request transaction so audit records commit atomically with business data."""
    return _audit_context.set((session, outbox_model))


def reset_audit_outbox(token: Token) -> None:
    _audit_context.reset(token)


def _serialize_state(state: str | dict | None) -> dict | None:
    if state is None:
        return None
    if isinstance(state, dict):
        return state
    return {"value": state}


async def log_audit(
    *,
    service_name: str,
    entity_type: str,
    entity_id: str,
    action: str,
    actor_id: str,
    before_state: str | dict | None = None,
    after_state: str | dict | None = None,
    note: str | None = None,
    audit_service_url: str | None = None,
) -> None:
    """Add an audit event to the active DB transaction's outbox."""
    context = _audit_context.get()
    if context is None:
        raise RuntimeError("Audit events require an active transaction-bound outbox")
    session, outbox_model = context
    payload: dict[str, Any] = {
        "entity_type": entity_type,
        "entity_id": entity_id,
        "action": action,
        "actor_id": actor_id,
        "before_state": _serialize_state(before_state),
        "after_state": _serialize_state(after_state),
        "note": note,
    }
    session.add(outbox_model(event_type="AUDIT_LOG_CREATED", payload=payload, status="PENDING"))
