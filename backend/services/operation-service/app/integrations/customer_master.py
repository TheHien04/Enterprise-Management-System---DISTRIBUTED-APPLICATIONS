from dataclasses import dataclass
from uuid import UUID

import httpx
from udpt_common.exceptions import ForbiddenError, ServiceUnavailableError
from udpt_common.internal_auth import signed_internal_headers

RESOLVE_PATH = "/api/v1/internal/customer-portal-accounts/resolve"


@dataclass(frozen=True)
class VerifiedCustomer:
    id: UUID
    code: str
    name: str


class CustomerMasterClient:
    """Resolve a logged-in portal subject against the contract service customer master."""

    def __init__(self, base_url: str | None = None, timeout: float = 5.0):
        if base_url is None:
            from app.core.config import settings

            base_url = settings.contract_service_url
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def resolve_portal_subject(self, subject: str) -> VerifiedCustomer:
        if not subject or len(subject) > 128:
            raise ForbiddenError(
                "This login identity cannot be linked because its subject exceeds the "
                "128-character customer-account limit. Contact your administrator."
            )
        body = {"oidc_subject": subject}
        try:
            headers = signed_internal_headers(
                "operation-service",
                method="POST",
                path=RESOLVE_PATH,
                json_body=body,
            )
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}{RESOLVE_PATH}", json=body, headers=headers
                )
                response.raise_for_status()
                response_body = response.json()
                if "data" not in response_body:
                    raise ValueError("Customer service response is missing data")
                data = response_body["data"]
                if data is None:
                    raise ForbiddenError(
                        "Your portal login is not linked to an active customer account. "
                        "Contact Sales or your company administrator."
                    )
                if not isinstance(data, dict):
                    raise ValueError("Customer service response has an invalid data shape")
                if data.get("status") != "ACTIVE":
                    raise ForbiddenError("Your customer account is not active. Contact Sales.")
                return VerifiedCustomer(
                    id=UUID(data["customer_id"]),
                    code=data["customer_code"],
                    name=data["customer_name"],
                )
        except ForbiddenError:
            raise
        except (httpx.HTTPError, KeyError, TypeError, ValueError, RuntimeError) as exc:
            raise ServiceUnavailableError(
                "Customer account verification is temporarily unavailable. Please retry."
            ) from exc
