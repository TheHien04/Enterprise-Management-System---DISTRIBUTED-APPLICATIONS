from dataclasses import dataclass
from typing import Annotated

from fastapi import Header, Request

from udpt_common.exceptions import ForbiddenError
from udpt_common.internal_auth import verify_user_assertion


@dataclass
class RequestUser:
    user_id: str
    roles: list[str]

    def has_role(self, role: str) -> bool:
        return role in self.roles or "ADMIN" in self.roles


async def get_request_user(
    request: Request,
    x_user_id: Annotated[str | None, Header()] = None,
    x_user_roles: Annotated[str | None, Header()] = None,
    x_udpt_user_timestamp: Annotated[str | None, Header()] = None,
    x_udpt_user_signature: Annotated[str | None, Header()] = None,
) -> RequestUser:
    user_id = x_user_id or ""
    roles_value = x_user_roles or ""
    body = await request.body()
    if not verify_user_assertion(
        user_id,
        roles_value,
        x_udpt_user_timestamp,
        x_udpt_user_signature,
        method=request.method,
        path=request.url.path + (f"?{request.url.query}" if request.url.query else ""),
        body=body,
    ):
        raise ForbiddenError("Trusted gateway identity required")
    roles = [r.strip() for r in roles_value.split(",") if r.strip()]
    return RequestUser(user_id=user_id, roles=roles)
