from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from udpt_common.audit_helper import bind_audit_outbox, reset_audit_outbox

from app.db.base import OutboxEvent
from app.db.session import SessionLocal


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        audit_token = bind_audit_outbox(session, OutboxEvent)
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            reset_audit_outbox(audit_token)


DbSession = Depends(get_db)
