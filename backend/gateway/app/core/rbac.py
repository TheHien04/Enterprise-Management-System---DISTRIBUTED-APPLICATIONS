"""Method and resource level authorization for requests sent through the gateway."""

from collections.abc import Mapping, Sequence


def _has_any(user_roles: set[str], allowed: set[str]) -> bool:
    return bool(user_roles & allowed)


def is_authorized_proxy_request(
    *,
    service: str,
    path: str,
    method: str,
    roles: Sequence[str],
    user_id: str,
    query: Mapping[str, str],
    demo_mode: bool = False,
) -> bool:
    """Return whether a JWT-authenticated user may make this gateway request.

    Object ownership checks that require database state stay in the owning service.
    Internal callbacks are never exposed through the public gateway.
    """
    user_roles = set(roles)
    method = method.upper()
    path = path.strip("/")

    if not user_roles or path == "internal" or path.startswith("internal/"):
        return False

    sales = {"SALES_STAFF", "SALES_MANAGER", "ADMIN"}
    sales_read = sales | {"LEGAL", "DIRECTOR"}

    if service == "customers":
        if path.endswith("/portal-accounts") or "/portal-accounts/" in path:
            return "ADMIN" in user_roles and method in {"GET", "POST", "DELETE"}
        return _has_any(user_roles, sales_read if method == "GET" else sales)

    if service == "contracts":
        if method == "GET":
            return _has_any(user_roles, sales_read)
        if method == "POST":
            if path == "":
                return _has_any(user_roles, {"SALES_STAFF", "ADMIN"})
            if path == "activate-due":
                return _has_any(user_roles, {"DIRECTOR", "ADMIN"})
            if path == "appendices" or (
                path.endswith("/submit") and path.startswith("appendices/")
            ):
                return _has_any(user_roles, {"SALES_STAFF", "SALES_MANAGER", "ADMIN"})
            if "/attachments" in path or path.endswith("/submit"):
                return _has_any(user_roles, {"SALES_STAFF", "ADMIN"})
            return _has_any(user_roles, {"SALES_MANAGER", "ADMIN"})
        if method == "PATCH":
            return _has_any(user_roles, {"SALES_STAFF", "SALES_MANAGER", "ADMIN"})
        return _has_any(user_roles, {"SALES_MANAGER", "ADMIN"})

    if service == "pricing":
        read_roles = {"SALES_STAFF", "SALES_MANAGER", "DIRECTOR", "ADMIN"}
        if path in {"catalog", "catalog/services"}:
            catalog_read_roles = read_roles | {"LEGAL", "ACCOUNTING", "OPERATIONS"}
            return (method == "GET" and _has_any(user_roles, catalog_read_roles)) or (
                method == "POST" and "ADMIN" in user_roles
            )
        if method == "GET":
            return _has_any(user_roles, read_roles)
        return method in {"POST", "PATCH"} and _has_any(user_roles, sales)

    if service == "operations":
        parts = path.split("/")
        if path == "quote-requests":
            if method == "GET":
                return _has_any(
                    user_roles,
                    {"CUSTOMER", "SALES_STAFF", "SALES_MANAGER", "DIRECTOR", "ADMIN"},
                )
            return method == "POST" and "CUSTOMER" in user_roles
        if len(parts) == 2 and parts[0] == "quote-requests":
            return method == "PATCH" and _has_any(
                user_roles, {"SALES_STAFF", "SALES_MANAGER", "ADMIN"}
            )
        if path == "locations/lookup":
            return method == "GET" and _has_any(
                user_roles,
                {
                    "OPERATIONS",
                    "DIRECTOR",
                    "ADMIN",
                    "CUSTOMER",
                    "SALES_STAFF",
                    "SALES_MANAGER",
                },
            )
        if path == "locations":
            return method == "GET" and _has_any(
                user_roles,
                {"OPERATIONS", "DIRECTOR", "ADMIN", "CUSTOMER", "SALES_STAFF", "SALES_MANAGER"},
            )
        if path == "shipments/customer":
            return method == "GET" and "CUSTOMER" in user_roles
        if path.startswith("shipments/customer/"):
            return method == "GET" and "CUSTOMER" in user_roles
        if path == "shipments/claims":
            return method == "GET" and _has_any(user_roles, {"CUSTOMER", "OPERATIONS", "ADMIN"})
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "claims":
            return method == "POST" and "CUSTOMER" in user_roles
        if len(parts) == 2 and parts == ["shipments", "claims"]:
            return method == "GET" and _has_any(user_roles, {"CUSTOMER", "OPERATIONS", "ADMIN"})
        if len(parts) == 3 and parts[:2] == ["shipments", "claims"]:
            return method == "PATCH" and _has_any(user_roles, {"OPERATIONS", "ADMIN"})
        if path == "shipments/documents":
            return method == "GET" and _has_any(user_roles, {"CUSTOMER", "OPERATIONS", "ADMIN"})
        if len(parts) == 4 and parts[:2] == ["shipments", "documents"]:
            return (
                method == "GET"
                and parts[3] == "download"
                and _has_any(user_roles, {"CUSTOMER", "OPERATIONS", "ADMIN"})
            )
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "documents":
            return method == "POST" and _has_any(user_roles, {"OPERATIONS", "ADMIN"})
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "customer-access":
            return method in {"GET", "PATCH"} and "ADMIN" in user_roles
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "reefer-devices":
            if method == "GET":
                return _has_any(user_roles, {"OPERATIONS", "DIRECTOR", "ADMIN"})
            return method == "POST" and "ADMIN" in user_roles
        if (
            len(parts) == 5
            and parts[0] == "shipments"
            and parts[2] == "reefer-devices"
            and parts[4] in {"rotate", "revoke"}
        ):
            return method == "POST" and "ADMIN" in user_roles
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "reefer-readings":
            return method == "GET" and _has_any(user_roles, {"OPERATIONS", "DIRECTOR", "ADMIN"})
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "sync":
            return method == "POST" and _has_any(user_roles, {"OPERATIONS", "ADMIN"})
        if len(parts) == 3 and parts[0] == "shipments" and parts[2] == "weather-risk":
            return method == "GET" and _has_any(user_roles, {"OPERATIONS", "DIRECTOR", "ADMIN"})
        allowed = (
            {"OPERATIONS", "DIRECTOR", "ADMIN"} if method == "GET" else {"OPERATIONS", "ADMIN"}
        )
        return method in {"GET", "POST", "PATCH", "DELETE"} and _has_any(user_roles, allowed)

    if service == "billing":
        if method == "POST" and path.endswith("/complete-esign") and not demo_mode:
            return False
        allowed = (
            {"ACCOUNTING", "DIRECTOR", "ADMIN"} if method == "GET" else {"ACCOUNTING", "ADMIN"}
        )
        return method in {"GET", "POST", "PATCH", "DELETE"} and _has_any(user_roles, allowed)

    if service == "esign":
        if method == "POST" and path.endswith("/start") and not demo_mode:
            # Provider selection and readiness are enforced by e-sign-service; this
            # allows a configured real provider without enabling mock completion.
            return _has_any(user_roles, {"ACCOUNTING", "ADMIN"})
        if method == "POST" and not demo_mode:
            return False  # Mock completion must never be public outside demo mode.
        allowed = (
            {"ACCOUNTING", "DIRECTOR", "ADMIN"} if method == "GET" else {"ACCOUNTING", "ADMIN"}
        )
        return method in {"GET", "POST"} and _has_any(user_roles, allowed)

    if service == "workflows":
        if path == "start":
            return False  # Started only by the owning domain service.
        if path == "outbox/stats":
            return method == "GET" and _has_any(user_roles, {"DIRECTOR", "ADMIN"})
        if path == "inbox":
            requested_role = query.get("role", "")
            return method == "GET" and (requested_role in user_roles or "ADMIN" in user_roles)
        # Approve/reject/revision and document visibility are checked by workflow-service.
        return method in {"GET", "POST"}

    if service == "notifications":
        if method == "GET":
            requested_user = query.get("user_id")
            return requested_user in {None, "", user_id}
        # Mark-read is ownership checked by notification-service. Create is internal-only.
        return method == "PATCH"

    if service == "audit":
        if method != "GET":
            return False
        entity_type = query.get("entity_type", "").upper()
        entity_id = query.get("entity_id", "")
        if not entity_type or not entity_id:
            return _has_any(user_roles, {"DIRECTOR", "ADMIN"})
        scoped_roles = {
            "CUSTOMER": {"SALES_STAFF", "SALES_MANAGER", "ADMIN"},
            "CONTRACT": sales_read,
            "APPENDIX": sales_read,
            "PRICE_LIST": {"SALES_STAFF", "SALES_MANAGER", "DIRECTOR", "ADMIN"},
            "BILLING_SHEET": {"ACCOUNTING", "DIRECTOR", "ADMIN"},
            "SIGNING_SESSION": {"ACCOUNTING", "DIRECTOR", "ADMIN"},
            "VOLUME": {"OPERATIONS", "DIRECTOR", "ADMIN"},
            "BILLING_PERIOD": {"OPERATIONS", "DIRECTOR", "ADMIN"},
            "WORKFLOW": {
                "SALES_STAFF",
                "SALES_MANAGER",
                "LEGAL",
                "ACCOUNTING",
                "DIRECTOR",
                "ADMIN",
            },
        }
        return _has_any(user_roles, scoped_roles.get(entity_type, {"DIRECTOR", "ADMIN"}))

    return False
