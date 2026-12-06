from dataclasses import dataclass

from fastapi import Request

from udpt_common.exceptions import ForbiddenError


@dataclass
class RequestUser:
    user_id: str
    roles: list[str]

    def has_role(self, role: str) -> bool:
        return role in self.roles or "ADMIN" in self.roles


async def get_request_user(
    request: Request,
) -> RequestUser:
    identity = getattr(request.state, "udpt_authenticated_user", None)
    if not identity:
        raise ForbiddenError("Trusted gateway identity required")
    user_id, roles_value = identity
    roles = [r.strip() for r in roles_value.split(",") if r.strip()]
    return RequestUser(user_id=user_id, roles=roles)
