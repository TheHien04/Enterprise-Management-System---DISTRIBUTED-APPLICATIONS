from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from udpt_common.audit_helper import log_audit
from udpt_common.exceptions import ConflictError, NotFoundError

from app.core.config import settings
from app.models.entities import CustomerPortalAccount
from app.repositories.customer_repo import CustomerRepository
from app.schemas.customer import CustomerPortalAccountCreate


class CustomerPortalAccountService:
    def __init__(self, repo: CustomerRepository):
        self.repo = repo

    async def list_for_customer(self, customer_id: UUID) -> list[CustomerPortalAccount]:
        if not await self.repo.get_by_id(customer_id):
            raise NotFoundError("Customer not found")
        return await self.repo.list_portal_accounts(customer_id)

    async def create(
        self,
        customer_id: UUID,
        payload: CustomerPortalAccountCreate,
        *,
        actor_id: str,
    ) -> CustomerPortalAccount:
        customer = await self.repo.get_by_id(customer_id)
        if not customer:
            raise NotFoundError("Customer not found")
        if customer.status != "ACTIVE":
            raise ConflictError("Portal access cannot be granted to a suspended customer")
        if await self.repo.get_active_portal_account_by_subject(payload.oidc_subject):
            raise ConflictError("This OIDC subject is already linked to an active customer")

        account = CustomerPortalAccount(
            customer_id=customer_id,
            oidc_subject=payload.oidc_subject,
            active=True,
            verified_by=actor_id,
            verification_note=payload.verification_note,
        )
        try:
            await self.repo.add_portal_account(account)
        except IntegrityError as exc:
            await self.repo.session.rollback()
            raise ConflictError(
                "This OIDC subject is already linked to an active customer"
            ) from exc

        await log_audit(
            service_name="contract-service",
            entity_type="CUSTOMER_PORTAL_ACCOUNT",
            entity_id=str(account.id),
            action="VERIFY_AND_LINK",
            actor_id=actor_id,
            after_state={
                "customer_id": str(customer_id),
                "oidc_subject": account.oidc_subject,
                "active": True,
                "verification_note": account.verification_note,
            },
            audit_service_url=settings.audit_service_url,
        )
        return account

    async def revoke(
        self, customer_id: UUID, account_id: UUID, *, actor_id: str
    ) -> CustomerPortalAccount:
        account = await self.repo.get_portal_account(account_id)
        if not account or account.customer_id != customer_id:
            raise NotFoundError("Customer portal account not found")
        if account.active:
            before = {"active": True, "customer_id": str(account.customer_id)}
            account.active = False
            account.revoked_at = datetime.now(UTC)
            await self.repo.session.flush()
            await log_audit(
                service_name="contract-service",
                entity_type="CUSTOMER_PORTAL_ACCOUNT",
                entity_id=str(account.id),
                action="REVOKE",
                actor_id=actor_id,
                before_state=before,
                after_state={"active": False, "customer_id": str(account.customer_id)},
                audit_service_url=settings.audit_service_url,
            )
        return account
