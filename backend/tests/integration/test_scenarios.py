"""Integration scenarios SC-01 through SC-12 from backend/tests/fixtures/scenarios.json."""

from __future__ import annotations

import asyncio
import os
import uuid
from pathlib import Path

import pytest

from backend.tests.conftest import (
    add_contract_attachment,
    approve_workflow,
    auth_headers,
    ensure_active_contract,
    ensure_billing_period,
    lock_billing_period,
    submit_contract,
)
from backend.tests.testing_utils import skip_or_fail

pytestmark = pytest.mark.integration
PROJECT_ROOT = Path(__file__).resolve().parents[3]


async def _compose(*args: str) -> None:
    compose_args = []
    project = os.getenv("UDPT_COMPOSE_PROJECT")
    override = os.getenv("UDPT_COMPOSE_OVERRIDE")
    if project:
        compose_args.extend(["-p", project, "-f", "docker-compose.yml"])
    if override:
        compose_args.extend(["-f", override])
    process = await asyncio.create_subprocess_exec(
        "docker",
        "compose",
        *compose_args,
        *args,
        cwd=PROJECT_ROOT,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=60)
    assert process.returncode == 0, (
        f"docker compose {' '.join(args)} failed: "
        f"{stdout.decode(errors='replace')} {stderr.decode(errors='replace')}"
    )


async def _wait_for_billing_approval(client, headers, sheet_id: str) -> dict:
    """Wait for the durable workflow callback's documented eventual consistency window."""
    deadline = asyncio.get_running_loop().time() + 15
    last_status = "unknown"
    while asyncio.get_running_loop().time() < deadline:
        response = await client.get(f"/api/v1/billing/billing-sheets/{sheet_id}", headers=headers)
        if response.status_code == 200:
            sheet = response.json()["data"]
            last_status = sheet.get("approval_status", "unknown")
            if last_status == "APPROVED":
                return sheet
        await asyncio.sleep(0.2)
    raise AssertionError(
        f"Workflow approval callback was not delivered within 15 seconds; "
        f"last billing approval status was {last_status}"
    )


@pytest.mark.asyncio
async def test_sc01_submit_contract_without_attachment(http_client, sale01_headers):
    """SC-01: Submit contract without attachment -> HTTP 422."""
    customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
    customers_response.raise_for_status()
    customer = next(c for c in customers_response.json()["data"] if c.get("status") == "ACTIVE")

    create_response = await http_client.post(
        "/api/v1/contracts/",
        headers=sale01_headers,
        json={
            "code": f"HD-SC01-{uuid.uuid4().hex[:8]}",
            "customer_id": customer["id"],
            "effective_from": "2026-07-01",
            "effective_to": "2026-12-31",
            "total_value": 1000000,
        },
    )
    assert create_response.status_code == 200, create_response.text
    contract = create_response.json()["data"]

    response = await submit_contract(http_client, sale01_headers, contract["id"])
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert "attachment" in body["error"]["message"].lower()


@pytest.mark.asyncio
async def test_sc02_overlapping_price_list(http_client, sale01_headers):
    """SC-02: Create overlapping price list -> HTTP 409."""
    payload = {
        "contract_code": "HD2026001",
        "version": "v-overlap-test",
        "effective_from": "2026-08-01",
        "effective_to": "2026-09-15",
        "items": [{"service_code": "DV001", "unit_price": 350000}],
    }
    response = await http_client.post(
        "/api/v1/pricing/price-lists",
        headers=sale01_headers,
        json=payload,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


@pytest.mark.asyncio
async def test_sc03_billing_expired_contract(http_client, sale01_headers, account01_headers):
    """SC-03: Create billing for expired contract period -> HTTP 422."""
    await ensure_active_contract(http_client, sale01_headers, "HD2026001")
    await ensure_billing_period(http_client, sale01_headers, "2027-01")
    response = await http_client.post(
        "/api/v1/billing/billing-sheets/generate",
        headers=account01_headers,
        params={"contract_code": "HD2026001", "period": "2027-01"},
    )
    assert response.status_code == 422
    assert "expired" in response.json()["error"]["message"].lower()


@pytest.mark.asyncio
async def test_sc04_snapshot_unit_price_unchanged_after_price_list_update(
    http_client, sale01_headers, account01_headers
):
    """SC-04: snapshot_unit_price frozen after billing generated (PAY-03); EFFECTIVE list immutable (PRC-05)."""
    await ensure_active_contract(http_client, sale01_headers, "HD2026001")
    await ensure_billing_period(http_client, sale01_headers, "2026-08")

    generate_response = await http_client.post(
        "/api/v1/billing/billing-sheets/generate",
        headers=account01_headers,
        params={"contract_code": "HD2026001", "period": "2026-08"},
    )
    if generate_response.status_code == 409:
        list_response = await http_client.get(
            "/api/v1/billing/billing-sheets",
            headers=account01_headers,
            params={"contract_code": "HD2026001", "period": "2026-08"},
        )
        list_response.raise_for_status()
        sheet = list_response.json()["data"][0]
    else:
        assert generate_response.status_code == 200, generate_response.text
        sheet = generate_response.json()["data"]

    snapshots_before = {
        item["service_code"]: item["snapshot_unit_price"] for item in sheet["items"]
    }

    lists_response = await http_client.get(
        "/api/v1/pricing/price-lists",
        headers=sale01_headers,
        params={"contract_code": "HD2026001"},
    )
    lists_response.raise_for_status()
    effective = next(
        (
            pl
            for pl in lists_response.json()["data"]
            if pl["status"] == "EFFECTIVE"
            and pl["effective_from"] <= "2026-08-15" <= pl["effective_to"]
        ),
        None,
    )
    assert effective is not None, "No EFFECTIVE price list covering Aug/2026"

    # PRC-05: mutating the EFFECTIVE list used for billing must fail
    mutate_response = await http_client.patch(
        f"/api/v1/pricing/price-lists/{effective['id']}",
        headers=sale01_headers,
        json={"items": [{"service_code": "DV003", "unit_price": 999999}]},
    )
    assert mutate_response.status_code == 422, mutate_response.text
    assert "PRC-05" in mutate_response.text or "new version" in mutate_response.text.lower()

    # Creating a new non-overlapping draft must not change existing snapshots
    create_response = await http_client.post(
        "/api/v1/pricing/price-lists",
        headers=sale01_headers,
        json={
            "contract_code": "HD2026001",
            "version": f"v-sc04-{uuid.uuid4().hex[:6]}",
            "effective_from": "2027-01-01",
            "effective_to": "2027-12-31",
            "items": [{"service_code": "DV003", "unit_price": 999999}],
        },
    )
    assert create_response.status_code == 200, create_response.text

    sheet_response = await http_client.get(
        f"/api/v1/billing/billing-sheets/{sheet['id']}",
        headers=account01_headers,
    )
    sheet_response.raise_for_status()
    snapshots_after = {
        item["service_code"]: item["snapshot_unit_price"]
        for item in sheet_response.json()["data"]["items"]
    }
    assert snapshots_after == snapshots_before
    assert snapshots_before.get("DV003") != 999999


@pytest.mark.asyncio
async def test_sc05_concurrent_approve_one_conflict(http_client, sale01_headers):
    """SC-05: Concurrent approve same workflow step -> one HTTP 409."""
    customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
    customers_response.raise_for_status()
    customer = next(c for c in customers_response.json()["data"] if c.get("status") == "ACTIVE")

    create_response = await http_client.post(
        "/api/v1/contracts/",
        headers=sale01_headers,
        json={
            "code": f"HD-SC05-{uuid.uuid4().hex[:8]}",
            "customer_id": customer["id"],
            "effective_from": "2026-07-01",
            "effective_to": "2026-12-31",
            "total_value": 1000000,
        },
    )
    assert create_response.status_code == 200, create_response.text
    contract = create_response.json()["data"]

    await add_contract_attachment(http_client, sale01_headers, contract["id"])
    submit_response = await submit_contract(http_client, sale01_headers, contract["id"])
    assert submit_response.status_code == 200, submit_response.text
    workflow_id = submit_response.json()["data"]["workflow_id"]

    progress_response = await http_client.get(
        f"/api/v1/workflows/{workflow_id}",
        headers=sale01_headers,
    )
    progress_response.raise_for_status()
    version = progress_response.json()["data"]["workflow"]["version"]

    sale_headers = await auth_headers(http_client, "sale02")

    async def approve_once() -> int:
        response = await http_client.post(
            f"/api/v1/workflows/{workflow_id}/approve",
            headers=sale_headers,
            json={"comment": "Concurrent approve"},
            params={"version": version},
        )
        return response.status_code

    statuses = await asyncio.gather(approve_once(), approve_once())
    assert 200 in statuses
    assert 409 in statuses, f"Expected one HTTP 409 for concurrent approve, got {statuses}"


@pytest.mark.asyncio
async def test_sc06_esign_fail_signing_status_failed(
    http_client, sale01_headers, account01_headers, director01_headers
):
    """SC-06: E-sign callback FAILED -> signing_status=FAILED, retry allowed."""
    await ensure_active_contract(http_client, sale01_headers, "HD2026001")
    sheets_response = await http_client.get(
        "/api/v1/billing/billing-sheets",
        headers=account01_headers,
        params={"contract_code": "HD2026001"},
    )
    sheets_response.raise_for_status()
    sheets_by_period = {sheet["period"]: sheet for sheet in sheets_response.json()["data"]}
    period = next(
        (
            f"2026-{month:02d}"
            for month in range(7, 13)
            if f"2026-{month:02d}" not in sheets_by_period
            or sheets_by_period[f"2026-{month:02d}"]["signing_status"] != "SIGNED"
        ),
        None,
    )
    if period is None:
        skip_or_fail("All course-demo billing periods for the e-sign scenario are already signed")

    if period not in sheets_by_period:
        ops_headers = await auth_headers(http_client, "ops01")
        await ensure_billing_period(http_client, sale01_headers, period, lock=False)
        volume_response = await http_client.get(
            "/api/v1/operations/volumes",
            headers=ops_headers,
            params={"contract_code": "HD2026001", "period": period},
        )
        volume_response.raise_for_status()
        if not volume_response.json()["data"]:
            create_volume = await http_client.post(
                "/api/v1/operations/volumes",
                headers=ops_headers,
                json={
                    "contract_code": "HD2026001",
                    "service_code": "DV003",
                    "quantity": 1,
                    "record_date": f"{period}-15",
                    "period": period,
                    "location_code": "VNSGN",
                },
            )
            assert create_volume.status_code == 200, create_volume.text
        await lock_billing_period(http_client, sale01_headers, period)

    generate_response = await http_client.post(
        "/api/v1/billing/billing-sheets/generate",
        headers=account01_headers,
        params={"contract_code": "HD2026001", "period": period, "tax_rate": 0},
    )
    if generate_response.status_code == 409:
        sheets = (
            await http_client.get(
                "/api/v1/billing/billing-sheets",
                headers=account01_headers,
                params={"contract_code": "HD2026001", "period": period},
            )
        ).json()["data"]
        sheet = sheets[0]
    else:
        assert generate_response.status_code == 200, generate_response.text
        sheet = generate_response.json()["data"]

    sheet_id = sheet["id"]
    if sheet.get("approval_status") == "REVISION_REQUESTED":
        reconcile_response = await http_client.post(
            f"/api/v1/billing/billing-sheets/{sheet_id}/reconcile",
            headers=account01_headers,
        )
        assert reconcile_response.status_code == 200, reconcile_response.text

    if sheet.get("approval_status") not in {"SUBMITTED", "APPROVED"}:
        submit_response = await http_client.post(
            f"/api/v1/billing/billing-sheets/{sheet_id}/submit",
            headers=account01_headers,
        )
        assert submit_response.status_code == 200, submit_response.text

    sheet = (
        await http_client.get(
            f"/api/v1/billing/billing-sheets/{sheet_id}",
            headers=account01_headers,
        )
    ).json()["data"]

    if sheet.get("approval_status") != "APPROVED":
        workflows = (
            await http_client.get(
                "/api/v1/workflows/inbox",
                headers=account01_headers,
                params={"role": "ACCOUNTING"},
            )
        ).json()["data"]
        match = next((w for w in workflows if w["document_id"] == sheet_id), None)
        if not match:
            workflows = (
                await http_client.get(
                    "/api/v1/workflows/inbox",
                    headers=director01_headers,
                    params={"role": "DIRECTOR"},
                )
            ).json()["data"]
            match = next((w for w in workflows if w["document_id"] == sheet_id), None)
        assert match, "Billing workflow not found"
        workflow_id = match["id"]
        if match.get("current_assignee_role") == "ACCOUNTING":
            assert (
                await approve_workflow(http_client, "account01", workflow_id)
            ).status_code == 200
        assert (await approve_workflow(http_client, "director01", workflow_id)).status_code == 200
        sheet = await _wait_for_billing_approval(http_client, account01_headers, sheet_id)

    if sheet.get("signing_status") in {"NONE", "FAILED", "CANCELLED"}:
        esign_response = await http_client.post(
            f"/api/v1/billing/billing-sheets/{sheet_id}/send-esign",
            headers=account01_headers,
        )
        assert esign_response.status_code == 200, esign_response.text

    fail_response = await http_client.post(
        f"/api/v1/billing/billing-sheets/{sheet_id}/complete-esign",
        headers=account01_headers,
        params={"success": False},
    )
    assert fail_response.status_code == 200, fail_response.text
    sheet = fail_response.json()["data"]
    assert sheet["signing_status"] == "FAILED"
    assert sheet["approval_status"] == "APPROVED"

    repeated_failure = await http_client.post(
        f"/api/v1/billing/billing-sheets/{sheet_id}/complete-esign",
        headers=account01_headers,
        params={"success": False},
    )
    assert repeated_failure.status_code == 200, repeated_failure.text
    assert repeated_failure.json()["data"]["signing_status"] == "FAILED"

    retry_response = await http_client.post(
        f"/api/v1/billing/billing-sheets/{sheet_id}/send-esign",
        headers=account01_headers,
    )
    assert retry_response.status_code == 200, retry_response.text
    assert retry_response.json()["data"]["signing_status"] == "SIGNING"

    session_response = await http_client.post(
        "/api/v1/esign/signing-sessions/start",
        headers=account01_headers,
        json={"document_type": "BILLING_SHEET", "document_id": sheet_id},
    )
    assert session_response.status_code == 200, session_response.text
    session_id = session_response.json()["data"]["id"]

    completed = await http_client.post(
        f"/api/v1/esign/signing-sessions/{session_id}/complete",
        headers=account01_headers,
        json={"success": True},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["data"]["status"] == "SIGNED"

    repeated_completion = await http_client.post(
        f"/api/v1/esign/signing-sessions/{session_id}/complete",
        headers=account01_headers,
        json={"success": True},
    )
    assert repeated_completion.status_code == 200, repeated_completion.text
    assert repeated_completion.json()["data"]["status"] == "SIGNED"

    billing_after_callback = await http_client.get(
        f"/api/v1/billing/billing-sheets/{sheet_id}",
        headers=account01_headers,
    )
    assert billing_after_callback.status_code == 200, billing_after_callback.text
    assert billing_after_callback.json()["data"]["signing_status"] == "SIGNED"

    exposed_internal_route = await http_client.post(
        f"/api/v1/billing/internal/billing-sheets/{sheet_id}/complete-esign",
        headers=account01_headers,
        params={"success": True},
    )
    assert exposed_internal_route.status_code == 403


@pytest.mark.asyncio
async def test_sc07_outbox_and_notification_resilience(
    http_client, sale01_headers, director01_headers
):
    """SC-07: Submit succeeds during notification outage; Kafka delivers after recovery (APR-07)."""
    notification_health_url = "/api/v1/notifications/health"
    healthy_response = await http_client.get(notification_health_url, headers=sale01_headers)
    assert healthy_response.status_code == 200, healthy_response.text

    before_stats = (
        await http_client.get("/api/v1/workflows/outbox/stats", headers=director01_headers)
    ).json()["data"]
    before_total = int(before_stats.get("pending", 0)) + int(before_stats.get("published", 0))

    service_stopped = False
    workflow_id = None
    try:
        await _compose("stop", "--timeout", "5", "notification-service")
        service_stopped = True

        for _ in range(15):
            unavailable = await http_client.get(notification_health_url, headers=sale01_headers)
            if unavailable.status_code != 200:
                break
            await asyncio.sleep(1)
        assert unavailable.status_code != 200, "Notification service did not stop"
        assert unavailable.status_code == 503, unavailable.text
        assert unavailable.json()["error"]["code"] in {
            "UPSTREAM_TIMEOUT",
            "UPSTREAM_UNAVAILABLE",
        }

        customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
        customers_response.raise_for_status()
        customer = next(c for c in customers_response.json()["data"] if c.get("status") == "ACTIVE")

        create_response = await http_client.post(
            "/api/v1/contracts/",
            headers=sale01_headers,
            json={
                "code": f"HD-SC07-{uuid.uuid4().hex[:8]}",
                "customer_id": customer["id"],
                "effective_from": "2026-07-01",
                "effective_to": "2026-12-31",
                "total_value": 1000000,
            },
        )
        assert create_response.status_code == 200, create_response.text
        contract = create_response.json()["data"]
        await add_contract_attachment(http_client, sale01_headers, contract["id"])
        submit_response = await submit_contract(http_client, sale01_headers, contract["id"])
        assert submit_response.status_code == 200, submit_response.text
        workflow_id = submit_response.json()["data"].get("workflow_id")
        assert workflow_id, "Business flow must succeed while notifications are unavailable"

        after_stats = (
            await http_client.get("/api/v1/workflows/outbox/stats", headers=director01_headers)
        ).json()["data"]
        after_total = int(after_stats.get("pending", 0)) + int(after_stats.get("published", 0))
        assert after_total >= before_total + 1, (
            f"Outbox must record events after submit (before={before_total}, after={after_total})"
        )
    finally:
        if service_stopped:
            await _compose("start", "notification-service")

    assert workflow_id, "Workflow was not created during notification outage"
    for _ in range(60):
        notify_health = await http_client.get(notification_health_url, headers=sale01_headers)
        if notify_health.status_code == 200:
            break
        await asyncio.sleep(1)
    assert notify_health.status_code == 200, "Notification service did not recover"

    sale02_headers = await auth_headers(http_client, "sale02")
    for _ in range(60):
        response = await http_client.get("/api/v1/notifications", headers=sale02_headers)
        response.raise_for_status()
        notifications = response.json()["data"]
        if any(
            item.get("event_type") == "WORKFLOW_SUBMITTED"
            and item.get("reference_id") == workflow_id
            for item in notifications
        ):
            break
        await asyncio.sleep(1)
    else:
        raise AssertionError("Kafka did not deliver the retained workflow event after recovery")


@pytest.mark.asyncio
async def test_sc08_wrong_assignee_approve_forbidden(http_client, sale01_headers, legal01_headers):
    """SC-08: Wrong role OR same-role wrong user -> HTTP 403 (APR-01)."""
    customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
    customers_response.raise_for_status()
    customer = next(c for c in customers_response.json()["data"] if c.get("status") == "ACTIVE")

    create_response = await http_client.post(
        "/api/v1/contracts/",
        headers=sale01_headers,
        json={
            "code": f"HD-SC08-{uuid.uuid4().hex[:8]}",
            "customer_id": customer["id"],
            "effective_from": "2026-07-01",
            "effective_to": "2026-12-31",
            "total_value": 1000000,
        },
    )
    assert create_response.status_code == 200, create_response.text
    contract = create_response.json()["data"]
    await add_contract_attachment(http_client, sale01_headers, contract["id"])
    submit_response = await submit_contract(http_client, sale01_headers, contract["id"])
    assert submit_response.status_code == 200, submit_response.text
    workflow_id = submit_response.json()["data"]["workflow_id"]

    # Wrong role
    wrong_role = await http_client.post(
        f"/api/v1/workflows/{workflow_id}/approve",
        headers=legal01_headers,
        json={"comment": "Wrong role approval attempt"},
    )
    assert wrong_role.status_code == 403
    assert wrong_role.json()["error"]["code"] == "FORBIDDEN"
    hidden_workflow = await http_client.get(
        f"/api/v1/workflows/{workflow_id}", headers=legal01_headers
    )
    assert hidden_workflow.status_code == 403

    # Same role, wrong user (sale01 submitted, so sale02 is assigned as independent reviewer).
    sale01_wrong_assignee = await auth_headers(http_client, "sale01")
    wrong_user = await http_client.post(
        f"/api/v1/workflows/{workflow_id}/approve",
        headers=sale01_wrong_assignee,
        json={"comment": "Same role, wrong assignee"},
    )
    assert wrong_user.status_code == 403
    assert wrong_user.json()["error"]["code"] == "FORBIDDEN"

    correct_assignee = await approve_workflow(http_client, "sale02", workflow_id)
    assert correct_assignee.status_code == 200, correct_assignee.text


@pytest.mark.asyncio
async def test_sc09_idempotency_key_double_submit(http_client, sale01_headers):
    """SC-09: Submit twice with same idempotency key -> single workflow instance."""
    customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
    customers_response.raise_for_status()
    customer = next(c for c in customers_response.json()["data"] if c.get("status") == "ACTIVE")

    contract_code = f"HD-SC09-{uuid.uuid4().hex[:8]}"
    create_response = await http_client.post(
        "/api/v1/contracts/",
        headers=sale01_headers,
        json={
            "code": contract_code,
            "customer_id": customer["id"],
            "effective_from": "2026-07-01",
            "effective_to": "2026-12-31",
            "total_value": 1000000,
        },
    )
    assert create_response.status_code == 200, create_response.text
    contract = create_response.json()["data"]

    await add_contract_attachment(http_client, sale01_headers, contract["id"])
    idempotency_key = f"sc09-{uuid.uuid4().hex}"
    first, second = await asyncio.gather(
        submit_contract(
            http_client, sale01_headers, contract["id"], idempotency_key=idempotency_key
        ),
        submit_contract(
            http_client, sale01_headers, contract["id"], idempotency_key=idempotency_key
        ),
    )
    mismatched_retry = await http_client.post(
        f"/api/v1/contracts/{contract['id']}/submit",
        headers={**sale01_headers, "X-Idempotency-Key": idempotency_key},
        json={"changed": True},
    )
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert mismatched_retry.status_code == 409, mismatched_retry.text
    assert first.json()["data"]["workflow_id"] == second.json()["data"]["workflow_id"]

    history_response = await http_client.get(
        f"/api/v1/workflows/document/CONTRACT/{contract['id']}/history",
        headers=sale01_headers,
    )
    history_response.raise_for_status()
    submit_actions = [
        entry for entry in history_response.json()["data"] if entry["action"] == "SUBMIT"
    ]
    assert len(submit_actions) == 1


@pytest.mark.asyncio
async def test_sc10_bill_sep_2026_uses_warehouse_price_120000(
    http_client, sale01_headers, ops01_headers, account01_headers
):
    """SC-10: Bill Sep/2026 uses warehouse (DV003) price 120000, not appendix 150000."""
    await ensure_active_contract(http_client, sale01_headers, "HD2026001")
    period = "2026-09"

    periods_response = await http_client.get("/api/v1/operations/periods", headers=ops01_headers)
    periods_response.raise_for_status()
    period_row = next(
        (item for item in periods_response.json()["data"] if item["period"] == period),
        None,
    )
    if not period_row:
        await ensure_billing_period(http_client, sale01_headers, period, lock=False)
        period_row = {"status": "OPEN"}

    if period_row["status"] == "OPEN":
        volume_response = await http_client.post(
            "/api/v1/operations/volumes",
            headers=ops01_headers,
            json={
                "contract_code": "HD2026001",
                "service_code": "DV003",
                "quantity": 30,
                "record_date": "2026-09-15",
                "period": period,
            },
        )
        assert volume_response.status_code == 200, volume_response.text
        await lock_billing_period(http_client, sale01_headers, period)
    elif period_row["status"] in {"RECONCILED", "LOCKED"}:
        volumes_response = await http_client.get(
            "/api/v1/operations/volumes",
            headers=ops01_headers,
            params={"contract_code": "HD2026001", "period": period},
        )
        volumes_response.raise_for_status()
        if not volumes_response.json()["data"]:
            skip_or_fail(f"Period {period} locked without volume data")
    else:
        await lock_billing_period(http_client, sale01_headers, period)

    generate_response = await http_client.post(
        "/api/v1/billing/billing-sheets/generate",
        headers=account01_headers,
        params={"contract_code": "HD2026001", "period": "2026-09"},
    )
    if generate_response.status_code == 409:
        sheets = (
            await http_client.get(
                "/api/v1/billing/billing-sheets",
                headers=account01_headers,
                params={"contract_code": "HD2026001", "period": "2026-09"},
            )
        ).json()["data"]
        sheet = sheets[0]
    else:
        assert generate_response.status_code == 200, generate_response.text
        sheet = generate_response.json()["data"]

    warehouse_line = next(
        (item for item in sheet["items"] if item["service_code"] == "DV003"),
        None,
    )
    assert warehouse_line is not None, "DV003 line missing from Sep/2026 billing"
    assert warehouse_line["snapshot_unit_price"] == 120000
    assert warehouse_line["unit_price"] == 120000
    assert warehouse_line["snapshot_unit_price"] != 150000


@pytest.mark.asyncio
async def test_sc11_role_boundaries_on_gateway(
    http_client, sale01_headers, manager01_headers, legal01_headers, director01_headers
):
    """SC-11: Role-specific read/write and ownership boundaries are enforced by the gateway."""
    # Legal needs customer labels on contract screens, but cannot manage customers.
    assert (await http_client.get("/api/v1/customers", headers=legal01_headers)).status_code == 200
    assert (
        await http_client.post(
            "/api/v1/customers",
            headers=legal01_headers,
            json={"code": "KH-SC11", "name": "Unauthorized Customer"},
        )
    ).status_code == 403

    # Contract submission belongs to Sales Staff; manager/legal/director can review only.
    assert (
        await http_client.get("/api/v1/contracts", headers=manager01_headers)
    ).status_code == 200
    assert (
        await http_client.post(
            "/api/v1/contracts",
            headers=manager01_headers,
            json={
                "code": f"HD-SC11-{uuid.uuid4().hex[:8]}",
                "customer_id": str(uuid.uuid4()),
                "effective_from": "2026-07-01",
                "effective_to": "2026-12-31",
                "total_value": 1000000,
            },
        )
    ).status_code == 403

    # Internal callbacks and workflow starts are unavailable through public routes.
    assert (
        await http_client.post(
            "/api/v1/pricing/internal/workflow-status",
            headers=sale01_headers,
            json={
                "document_type": "PRICE_LIST",
                "document_id": str(uuid.uuid4()),
                "workflow_status": "APPROVED",
            },
        )
    ).status_code == 403
    assert (
        await http_client.post(
            "/api/v1/workflows/start",
            headers=sale01_headers,
            json={
                "document_type": "CONTRACT",
                "document_id": str(uuid.uuid4()),
                "submitted_by": "sale01",
            },
        )
    ).status_code == 403

    # Private feeds stay private even when the user supplies another account's ID.
    assert (
        await http_client.get(
            "/api/v1/notifications", headers=sale01_headers, params={"user_id": "account01"}
        )
    ).status_code == 403
    assert (await http_client.get("/api/v1/audit", headers=sale01_headers)).status_code == 403
    assert (
        await http_client.get(
            "/api/v1/workflows/inbox", headers=sale01_headers, params={"role": "ACCOUNTING"}
        )
    ).status_code == 403

    # Director can inspect billing but cannot operate accounting controls.
    assert (
        await http_client.get("/api/v1/billing/billing-sheets", headers=director01_headers)
    ).status_code == 200
    assert (
        await http_client.post(
            "/api/v1/billing/billing-sheets/generate",
            headers=director01_headers,
            params={"contract_code": "HD2026001", "period": "2026-08"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_sc12_unlocode_search_and_transport_route_validation(http_client, ops01_headers):
    """SC-12: Search real UN/LOCODEs and reject unapproved or incomplete transportation routes."""
    locations_response = await http_client.get(
        "/api/v1/operations/locations",
        headers=ops01_headers,
        params={"country_code": "VN", "q": "Ho Chi Minh City", "function": "4"},
    )
    assert locations_response.status_code == 200, locations_response.text
    locations = locations_response.json()["data"]
    assert any(
        row["code"] == "VNSGN" and row["status"] in {"AA", "AC", "AF", "AI", "AM", "AQ", "AS"}
        for row in locations
    )

    unapproved_response = await http_client.get(
        "/api/v1/operations/locations",
        headers=ops01_headers,
        params={"country_code": "VN", "q": "VN7BR", "approved_only": "false"},
    )
    assert unapproved_response.status_code == 200, unapproved_response.text
    assert unapproved_response.json()["data"][0]["status"] == "RL"

    period = "2099-01"
    periods_response = await http_client.get("/api/v1/operations/periods", headers=ops01_headers)
    periods_response.raise_for_status()
    if not any(row["period"] == period for row in periods_response.json()["data"]):
        create_period = await http_client.post(
            "/api/v1/operations/periods", headers=ops01_headers, json={"period": period}
        )
        assert create_period.status_code == 200, create_period.text

    base = {
        "contract_code": f"HD-SC12-{uuid.uuid4().hex[:8]}",
        "service_code": "DV004",
        "quantity": 1,
        "record_date": "2099-01-15",
        "period": period,
    }
    missing_route = await http_client.post(
        "/api/v1/operations/volumes", headers=ops01_headers, json=base
    )
    assert missing_route.status_code == 422

    unapproved_location = await http_client.post(
        "/api/v1/operations/volumes",
        headers=ops01_headers,
        json={**base, "service_code": "DV003", "location_code": "VN7BR"},
    )
    assert unapproved_location.status_code == 422

    non_road_route = await http_client.post(
        "/api/v1/operations/volumes",
        headers=ops01_headers,
        json={
            **base,
            "origin_location_code": "VNDAD",
            "destination_location_code": "VNSGN",
        },
    )
    assert non_road_route.status_code == 422
    assert "road function 3" in non_road_route.json()["error"]["message"]

    created = await http_client.post(
        "/api/v1/operations/volumes",
        headers=ops01_headers,
        json={**base, "origin_location_code": "VNSGN", "destination_location_code": "VNHPH"},
    )
    assert created.status_code == 200, created.text
    assert created.json()["data"]["origin_location_code"] == "VNSGN"
    assert created.json()["data"]["destination_location_code"] == "VNHPH"


@pytest.mark.asyncio
async def test_authenticated_user_is_recorded_for_contract_creation(http_client, sale01_headers):
    customers_response = await http_client.get("/api/v1/customers/", headers=sale01_headers)
    customers_response.raise_for_status()
    customer = next(row for row in customers_response.json()["data"] if row["status"] == "ACTIVE")

    created = await http_client.post(
        "/api/v1/contracts/",
        headers=sale01_headers,
        json={
            "code": f"HD-AUDIT-{uuid.uuid4().hex[:8]}",
            "customer_id": customer["id"],
            "effective_from": "2026-07-01",
            "effective_to": "2026-12-31",
            "total_value": 1_000_000,
        },
    )
    assert created.status_code == 200, created.text
    contract_id = created.json()["data"]["id"]

    admin_headers = await auth_headers(http_client, "admin01")
    entries = []
    for _ in range(20):
        audit_response = await http_client.get(
            "/api/v1/audit",
            headers=admin_headers,
            params={"entity_type": "CONTRACT", "entity_id": contract_id},
        )
        assert audit_response.status_code == 200, audit_response.text
        entries = audit_response.json()["data"]
        if any(entry["action"] == "CREATE" and entry["actor_id"] == "sale01" for entry in entries):
            break
        await asyncio.sleep(0.25)
    assert any(
        entry["action"] == "CREATE" and entry["actor_id"] == "sale01" for entry in entries
    ), entries
