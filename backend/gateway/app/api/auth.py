from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from udpt_common.auth import create_access_token
from udpt_common.demo_mode import require_demo_mode

from app.core.config import settings
from app.core.deps import get_current_user

router = APIRouter()

# Demo users — replace with DB lookup in production
DEMO_USERS = {
    "sale01": {"roles": ["SALES_STAFF"], "name": "Sales Staff 01"},
    "sale02": {"roles": ["SALES_STAFF"], "name": "Sales Staff 02"},
    "manager01": {"roles": ["SALES_MANAGER"], "name": "Sales Manager 01"},
    "legal01": {"roles": ["LEGAL"], "name": "Legal 01"},
    "account01": {"roles": ["ACCOUNTING"], "name": "Accountant 01"},
    "director01": {"roles": ["DIRECTOR"], "name": "Director 01"},
    "ops01": {"roles": ["OPERATIONS"], "name": "Operations Staff 01"},
    "customer01": {"roles": ["CUSTOMER"], "name": "Demo Customer 01"},
    "admin01": {"roles": ["ADMIN"], "name": "System Admin"},
}


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    roles: list[str]
    full_name: str


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest):
    require_demo_mode(settings.demo_mode, "Demo password login")
    user = DEMO_USERS.get(payload.username)
    # The demo-only password rule is intentionally simple and cannot be enabled outside demo mode.
    if not user or payload.password != payload.username:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    token = create_access_token(
        subject=payload.username,
        roles=user["roles"],
        secret=settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    return LoginResponse(
        access_token=token,
        username=payload.username,
        roles=user["roles"],
        full_name=user["name"],
    )


@router.get("/session")
async def current_session(user: dict[str, Any] = Depends(get_current_user)):
    """Return the identity profile and role mapping validated by the gateway."""
    username = str(user.get("username") or user.get("sub") or "")
    roles = user.get("roles") if isinstance(user.get("roles"), list) else []
    return {
        "username": username,
        "roles": roles,
        "full_name": str(user.get("name") or username),
        "subject": str(user.get("sub") or ""),
    }
