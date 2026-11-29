"""Shared pytest fixtures for UDPT backend tests."""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from backend.tests.testing_utils import skip_or_fail

GATEWAY_URL = os.getenv("UDPT_GATEWAY_URL", "http://127.0.0.1:8080")

USER_CREDENTIALS: dict[str, tuple[str, str]] = {
    "sale01": ("sale01", "sale01"),
    "sale02": ("sale02", "sale02"),
    "manager01": ("manager01", "manager01"),
    "legal01": ("legal01", "legal01"),
    "account01": ("account01", "account01"),
    "director01": ("director01", "director01"),
    "ops01": ("ops01", "ops01"),
    "customer01": ("customer01", "customer01"),
    "admin01": ("admin01", "admin01"),
}

CONTRACT_APPROVAL_CHAIN = ("manager01", "legal01", "account01", "director01")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: integration tests requiring a running UDPT stack",
    )
    config.addinivalue_line(
        "markers",
        "flaky: tests that may be skipped when race timing is unreliable",
    )


@pytest.fixture(scope="session")
def gateway_url() -> str:
    return GATEWAY_URL


@pytest.fixture(scope="session")
def stack_available(gateway_url: str) -> str:
    """Wait for the gateway and a database-backed upstream before integration tests."""
    deadline = time.monotonic() + 45
    username, password = USER_CREDENTIALS["ops01"]
    last_state = "gateway has not answered yet"

    with httpx.Client(timeout=2.0) as client:
        while time.monotonic() < deadline:
            try:
                health = client.get(f"{gateway_url}/health")
                if health.status_code != 200:
                    last_state = f"gateway health returned {health.status_code}"
                else:
                    login = client.post(
                        f"{gateway_url}/api/v1/auth/login",
                        json={"username": username, "password": password},
                    )
                    if login.status_code != 200:
                        last_state = f"demo auth returned {login.status_code}"
                    else:
                        token = login.json().get("access_token")
                        periods = client.get(
                            f"{gateway_url}/api/v1/operations/periods",
                            headers={"Authorization": f"Bearer {token}"},
                        )
                        if periods.status_code == 200:
                            return gateway_url
                        last_state = f"operations upstream returned {periods.status_code}"
            except httpx.HTTPError as exc:
                last_state = str(exc)
            time.sleep(0.5)

    skip_or_fail(f"Integration stack not ready at {gateway_url} after 45 seconds ({last_state})")
    return gateway_url


@pytest.fixture
async def http_client(gateway_url: str, stack_available: str) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(base_url=gateway_url, timeout=30.0) as client:
        yield client


async def login(client: httpx.AsyncClient, username: str, password: str | None = None) -> str:
    pwd = password or username
    response = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": pwd},
    )
    response.raise_for_status()
    return response.json()["access_token"]


async def auth_headers(client: httpx.AsyncClient, username: str) -> dict[str, str]:
    user, password = USER_CREDENTIALS.get(username, (username, username))
    token = await login(client, user, password)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def sale01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "sale01")


@pytest.fixture
async def manager01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "manager01")


@pytest.fixture
async def legal01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "legal01")


@pytest.fixture
async def account01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "account01")


@pytest.fixture
async def director01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "director01")


@pytest.fixture
async def ops01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "ops01")


@pytest.fixture
async def customer01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "customer01")


@pytest.fixture
async def admin01_headers(http_client: httpx.AsyncClient) -> dict[str, str]:
    return await auth_headers(http_client, "admin01")


async def get_contract_by_code(
    client: httpx.AsyncClient, headers: dict[str, str], code: str
) -> dict[str, Any]:
    response = await client.get("/api/v1/contracts/", headers=headers)
    response.raise_for_status()
    for contract in response.json()["data"]:
        if contract["code"] == code:
            return contract
    raise AssertionError(f"Contract {code} not found")


async def add_contract_attachment(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    contract_id: str,
    file_name: str = "contract.pdf",
) -> None:
    response = await client.post(
        f"/api/v1/contracts/{contract_id}/attachments",
        headers=headers,
        json={"file_name": file_name, "file_url": f"https://demo/{file_name}"},
    )
    response.raise_for_status()


async def submit_contract(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    contract_id: str,
    idempotency_key: str | None = None,
) -> httpx.Response:
    extra_headers = dict(headers)
    if idempotency_key:
        extra_headers["X-Idempotency-Key"] = idempotency_key
    return await client.post(
        f"/api/v1/contracts/{contract_id}/submit",
        headers=extra_headers,
    )


async def approve_workflow(
    client: httpx.AsyncClient,
    username: str,
    workflow_id: str,
    version: int | None = None,
) -> httpx.Response:
    headers = await auth_headers(client, username)
    params = {"version": version} if version is not None else None
    return await client.post(
        f"/api/v1/workflows/{workflow_id}/approve",
        headers=headers,
        json={"comment": "Approved in integration test"},
        params=params,
    )


async def approve_contract_fully(
    client: httpx.AsyncClient,
    contract_id: str,
    workflow_id: str,
) -> None:
    viewer_headers = await auth_headers(client, "sale01")
    progress_response = await client.get(f"/api/v1/workflows/{workflow_id}", headers=viewer_headers)
    progress_response.raise_for_status()
    first_reviewer = progress_response.json()["data"]["workflow"]["current_assignee_user_id"]
    for username in (first_reviewer, *CONTRACT_APPROVAL_CHAIN):
        response = await approve_workflow(client, username, workflow_id)
        assert response.status_code == 200, response.text


async def activate_due_contracts(client: httpx.AsyncClient, headers: dict[str, str]) -> None:
    director_headers = await auth_headers(client, "director01")
    response = await client.post("/api/v1/contracts/activate-due", headers=director_headers)
    response.raise_for_status()


async def ensure_active_contract(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    code: str = "HD2026001",
) -> dict[str, Any]:
    contract = await get_contract_by_code(client, headers, code)
    if contract["status"] in {"ACTIVE", "APPROVED"}:
        if contract["status"] == "APPROVED":
            await activate_due_contracts(client, headers)
            contract = await get_contract_by_code(client, headers, code)
        return contract

    if contract["status"] == "DRAFT":
        await add_contract_attachment(client, headers, contract["id"])
        submit_response = await submit_contract(client, headers, contract["id"])
        assert submit_response.status_code == 200, submit_response.text
        contract = submit_response.json()["data"]
    elif contract["status"] == "UNDER_REVIEW" and contract.get("workflow_id"):
        pass
    else:
        skip_or_fail(f"Contract {code} in unexpected state: {contract['status']}")

    workflow_id = contract.get("workflow_id")
    if not workflow_id:
        contract = await get_contract_by_code(client, headers, code)
        workflow_id = contract.get("workflow_id")
    if not workflow_id:
        skip_or_fail(f"No workflow for contract {code}")

    if contract["status"] == "UNDER_REVIEW":
        await approve_contract_fully(client, contract["id"], workflow_id)
        await activate_due_contracts(client, headers)

    contract = await get_contract_by_code(client, headers, code)
    if contract["status"] not in {"ACTIVE", "APPROVED"}:
        skip_or_fail(f"Could not activate contract {code}: status={contract['status']}")
    return contract


async def ensure_billing_period(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    period: str,
    *,
    lock: bool = True,
) -> None:
    # Operations API is restricted to OPERATIONS/DIRECTOR/ADMIN roles.
    ops_headers = await auth_headers(client, "ops01")
    periods_response = await client.get("/api/v1/operations/periods", headers=ops_headers)
    periods_response.raise_for_status()
    periods = periods_response.json()["data"]
    match = next((item for item in periods if item["period"] == period), None)
    if not match:
        create_response = await client.post(
            "/api/v1/operations/periods",
            headers=ops_headers,
            json={"period": period},
        )
        assert create_response.status_code == 200, create_response.text
        match = create_response.json()["data"]
    if lock and match["status"] != "LOCKED":
        lock_response = await client.post(
            f"/api/v1/operations/periods/{period}/lock",
            headers=ops_headers,
        )
        assert lock_response.status_code == 200, lock_response.text


async def lock_billing_period(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    period: str,
) -> None:
    await ensure_billing_period(client, headers, period, lock=True)
