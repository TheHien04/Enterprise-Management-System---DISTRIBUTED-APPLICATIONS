from backend.gateway.app.core.rbac import is_authorized_proxy_request


def allowed(
    service: str,
    path: str = "",
    method: str = "GET",
    roles: tuple[str, ...] = ("SALES_STAFF",),
    user_id: str = "sale01",
    query: dict[str, str] | None = None,
    demo_mode: bool = False,
) -> bool:
    return is_authorized_proxy_request(
        service=service,
        path=path,
        method=method,
        roles=roles,
        user_id=user_id,
        query=query or {},
        demo_mode=demo_mode,
    )


def test_customer_reference_read_is_broader_than_customer_write():
    assert allowed("customers", roles=("LEGAL",))
    assert not allowed("customers", method="POST", roles=("LEGAL",))
    assert allowed("customers", method="POST", roles=("SALES_MANAGER",))


def test_customer_portal_identity_mapping_is_admin_only():
    path = "customer-id/portal-accounts"
    assert allowed("customers", path=path, method="GET", roles=("ADMIN",))
    assert allowed("customers", path=path, method="POST", roles=("ADMIN",))
    assert allowed("customers", path=f"{path}/account-id", method="DELETE", roles=("ADMIN",))
    for role in ("SALES_STAFF", "SALES_MANAGER", "CUSTOMER", "DIRECTOR"):
        assert not allowed("customers", path=path, method="GET", roles=(role,))
        assert not allowed("customers", path=path, method="POST", roles=(role,))
    assert not allowed("customers", path=path, method="PUT", roles=("ADMIN",))


def test_only_sales_staff_or_admin_can_create_and_submit_contracts():
    assert not allowed("contracts", method="POST", roles=("SALES_MANAGER",))
    assert not allowed("contracts", method="POST", roles=("LEGAL",))
    assert allowed("contracts", method="POST", roles=("SALES_STAFF",))
    assert allowed("contracts", method="POST", path="123/submit", roles=("SALES_STAFF",))
    assert allowed("contracts", path="", roles=("DIRECTOR",))


def test_internal_routes_and_workflow_start_are_not_public_gateway_routes():
    assert not allowed("pricing", path="internal/workflow-status", method="POST", roles=("ADMIN",))
    assert not allowed("contracts", path="internal/appendices", roles=("ACCOUNTING",))
    assert not allowed("workflows", path="start", method="POST", roles=("ADMIN",))


def test_audit_full_feed_is_restricted_but_entity_feed_is_scoped_by_role():
    assert not allowed("audit", roles=("SALES_STAFF",))
    assert allowed(
        "audit",
        roles=("SALES_STAFF",),
        query={"entity_type": "CONTRACT", "entity_id": "contract-1"},
    )
    assert not allowed(
        "audit",
        roles=("SALES_STAFF",),
        query={"entity_type": "BILLING_SHEET", "entity_id": "sheet-1"},
    )


def test_notifications_are_self_scoped_and_billing_is_read_only_for_director():
    assert not allowed("notifications", query={"user_id": "account01"})
    assert allowed("notifications", query={"user_id": "sale01"})
    assert not allowed("notifications", method="POST")
    assert allowed("billing", roles=("DIRECTOR",))
    assert not allowed("billing", method="POST", roles=("DIRECTOR",))


def test_inbox_role_must_match_signed_in_role():
    assert not allowed(
        "workflows", path="inbox", roles=("SALES_STAFF",), query={"role": "ACCOUNTING"}
    )
    assert allowed("workflows", path="inbox", roles=("SALES_STAFF",), query={"role": "SALES_STAFF"})


def test_director_can_read_operations_but_cannot_change_them():
    assert allowed("operations", method="GET", roles=("DIRECTOR",))
    assert not allowed("operations", method="POST", roles=("DIRECTOR",))


def test_internal_teams_can_read_service_names_without_pricing_write_access():
    for role in ("SALES_STAFF", "LEGAL", "ACCOUNTING", "OPERATIONS", "DIRECTOR"):
        assert allowed("pricing", path="catalog/services", roles=(role,))
        assert not allowed("pricing", path="catalog/services", method="POST", roles=(role,))
    assert not allowed("pricing", path="catalog/services", roles=("CUSTOMER",))
    assert allowed("pricing", path="catalog/services", method="POST", roles=("ADMIN",))


def test_customer_role_is_restricted_to_assigned_shipment_routes():
    assert allowed("operations", path="locations/lookup", roles=("CUSTOMER",))
    assert allowed("operations", path="locations", roles=("CUSTOMER",))
    assert not allowed("operations", path="locations/lookup", method="POST", roles=("CUSTOMER",))
    assert allowed("operations", path="shipments/customer", roles=("CUSTOMER",))
    assert allowed("operations", path="shipments/customer/ship-1", roles=("CUSTOMER",))
    assert not allowed("operations", path="shipments", roles=("CUSTOMER",))
    assert not allowed("operations", path="shipments/ship-1", roles=("CUSTOMER",))
    assert not allowed(
        "operations", path="shipments/customer-access", method="PATCH", roles=("CUSTOMER",)
    )
    assert allowed(
        "operations", path="shipments/ship-1/customer-access", method="PATCH", roles=("ADMIN",)
    )
    assert allowed(
        "operations", path="shipments/ship-1/customer-access", method="GET", roles=("ADMIN",)
    )
    assert not allowed(
        "operations", path="shipments/ship-1/customer-access", method="GET", roles=("OPERATIONS",)
    )


def test_quote_request_permissions_are_scoped_by_customer_and_sales_role():
    assert allowed("operations", path="locations", roles=("CUSTOMER",))
    assert allowed("operations", path="quote-requests", roles=("CUSTOMER",))
    assert allowed("operations", path="quote-requests", method="POST", roles=("CUSTOMER",))
    assert not allowed("operations", path="quote-requests", method="PATCH", roles=("CUSTOMER",))
    assert not allowed("operations", path="quote-requests", method="POST", roles=("SALES_STAFF",))
    assert allowed("operations", path="quote-requests", method="GET", roles=("SALES_STAFF",))
    assert allowed(
        "operations", path="quote-requests/abc", method="PATCH", roles=("SALES_MANAGER",)
    )
    assert not allowed("operations", path="quote-requests/abc", method="PATCH", roles=("DIRECTOR",))


def test_reefer_device_provisioning_is_admin_only_and_readings_are_operations_scoped():
    assert allowed(
        "operations", path="shipments/ship-1/reefer-devices", method="POST", roles=("ADMIN",)
    )
    assert not allowed(
        "operations", path="shipments/ship-1/reefer-devices", method="POST", roles=("OPERATIONS",)
    )
    assert allowed(
        "operations", path="shipments/ship-1/reefer-devices", method="GET", roles=("OPERATIONS",)
    )
    assert allowed(
        "operations",
        path="shipments/ship-1/reefer-devices/device-1/rotate",
        method="POST",
        roles=("ADMIN",),
    )
    assert not allowed(
        "operations",
        path="shipments/ship-1/reefer-devices/device-1/revoke",
        method="POST",
        roles=("OPERATIONS",),
    )
    assert allowed("operations", path="shipments/ship-1/reefer-readings", roles=("DIRECTOR",))
    assert not allowed("operations", path="shipments/ship-1/reefer-readings", roles=("CUSTOMER",))


def test_weather_context_is_operations_scoped_and_read_only():
    path = "shipments/ship-1/weather-risk"
    assert allowed("operations", path=path, roles=("OPERATIONS",))
    assert allowed("operations", path=path, roles=("DIRECTOR",))
    assert not allowed("operations", path=path, roles=("CUSTOMER",))
    assert not allowed("operations", path=path, method="POST", roles=("OPERATIONS",))


def test_signing_start_can_reach_provider_but_mock_completion_is_demo_only():
    assert allowed(
        "esign", "signing-sessions/start", "POST", roles=("ACCOUNTING",), demo_mode=False
    )
    assert not allowed(
        "esign", "signing-sessions/start", "POST", roles=("SALES_STAFF",), demo_mode=False
    )
    assert not allowed(
        "esign", "signing-sessions/session-1/complete", "POST", roles=("ACCOUNTING",)
    )
    assert not allowed(
        "billing", "billing-sheets/sheet-1/complete-esign", "POST", roles=("ACCOUNTING",)
    )
    assert not allowed(
        "billing",
        "internal/billing-sheets/sheet-1/complete-esign",
        "POST",
        roles=("ACCOUNTING",),
        demo_mode=True,
    )
    assert allowed(
        "esign",
        "signing-sessions/session-1/complete",
        "POST",
        roles=("ACCOUNTING",),
        demo_mode=True,
    )
    assert allowed(
        "billing",
        "billing-sheets/sheet-1/complete-esign",
        "POST",
        roles=("ACCOUNTING",),
        demo_mode=True,
    )
