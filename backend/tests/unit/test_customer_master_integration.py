import importlib.util
import sys
from pathlib import Path
from uuid import UUID

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
CUSTOMER_MASTER_PATH = (
    ROOT / "backend/services/operation-service/app/integrations/customer_master.py"
)
spec = importlib.util.spec_from_file_location(
    "operation_customer_master_under_test", CUSTOMER_MASTER_PATH
)
customer_master = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = customer_master
spec.loader.exec_module(customer_master)
CustomerMasterClient = customer_master.CustomerMasterClient
from udpt_common.exceptions import ForbiddenError, ServiceUnavailableError


class FakeAsyncClient:
    response: httpx.Response
    requests: list[dict]

    def __init__(self, *, timeout: float):
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def post(self, url: str, *, json: dict, headers: dict) -> httpx.Response:
        self.requests.append(
            {"url": url, "json": json, "headers": headers, "timeout": self.timeout}
        )
        return self.response


@pytest.fixture(autouse=True)
def reset_fake_client(monkeypatch):
    FakeAsyncClient.requests = []
    monkeypatch.setattr(
        customer_master,
        "signed_internal_headers",
        lambda *_args, **_kwargs: {"signed": "yes"},
    )
    monkeypatch.setattr(customer_master.httpx, "AsyncClient", FakeAsyncClient)


@pytest.mark.asyncio
async def test_customer_master_resolves_subject_over_signed_service_request():
    customer_id = UUID("18d2ef67-6e0f-4eb1-9df1-488caa4fa419")
    FakeAsyncClient.response = httpx.Response(
        200,
        json={
            "data": {
                "customer_id": str(customer_id),
                "customer_code": "CUS-001",
                "customer_name": "Example Freight",
                "status": "ACTIVE",
            }
        },
        request=httpx.Request("POST", "http://contract-service:8001/resolve"),
    )

    result = await CustomerMasterClient("http://contract-service:8001").resolve_portal_subject(
        "oidc|customer-01"
    )

    assert result.id == customer_id
    assert result.code == "CUS-001"
    assert result.name == "Example Freight"
    assert FakeAsyncClient.requests == [
        {
            "url": "http://contract-service:8001/api/v1/internal/customer-portal-accounts/resolve",
            "json": {"oidc_subject": "oidc|customer-01"},
            "headers": {"signed": "yes"},
            "timeout": 5.0,
        }
    ]


@pytest.mark.asyncio
async def test_customer_master_rejects_unmapped_subject_without_falling_back_to_user_input():
    FakeAsyncClient.response = httpx.Response(
        200,
        json={"data": None},
        request=httpx.Request("POST", "http://contract-service:8001/resolve"),
    )

    with pytest.raises(ForbiddenError, match="not linked to an active customer account"):
        await CustomerMasterClient("http://contract-service:8001").resolve_portal_subject(
            "unmapped-subject"
        )


@pytest.mark.asyncio
async def test_customer_master_rejects_oversized_subject_before_service_call():
    with pytest.raises(ForbiddenError, match="128-character customer-account limit"):
        await CustomerMasterClient("http://contract-service:8001").resolve_portal_subject("x" * 129)

    assert FakeAsyncClient.requests == []


@pytest.mark.asyncio
async def test_customer_master_fails_closed_when_contract_service_is_unavailable():
    FakeAsyncClient.response = httpx.Response(
        503,
        json={"detail": "unavailable"},
        request=httpx.Request("POST", "http://contract-service:8001/resolve"),
    )

    with pytest.raises(ServiceUnavailableError, match="verification is temporarily unavailable"):
        await CustomerMasterClient("http://contract-service:8001").resolve_portal_subject(
            "oidc|customer-01"
        )
