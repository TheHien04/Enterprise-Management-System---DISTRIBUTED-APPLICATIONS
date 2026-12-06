"""Validate demo identities and cross-service seed references."""

from __future__ import annotations

import ast
import json
from datetime import date
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SEED_PATH = ROOT / "config/seed_data.json"


def _seed() -> dict:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def _unique(values: list[str], label: str) -> None:
    assert len(values) == len(set(values)), f"{label} must be unique"


def test_demo_seed_accounts_match_gateway_demo_accounts():
    seed = _seed()
    source = ast.parse((ROOT / "backend/gateway/app/api/auth.py").read_text(encoding="utf-8"))
    assignment = next(
        node
        for node in source.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "DEMO_USERS" for target in node.targets
        )
    )
    assert isinstance(assignment.value, ast.Dict)

    gateway_roles = {}
    for key, value in zip(assignment.value.keys, assignment.value.values, strict=True):
        assert isinstance(key, ast.Constant) and isinstance(key.value, str)
        assert isinstance(value, ast.Dict)
        roles_node = next(
            item
            for item_key, item in zip(value.keys, value.values, strict=True)
            if isinstance(item_key, ast.Constant) and item_key.value == "roles"
        )
        assert isinstance(roles_node, ast.List)
        gateway_roles[key.value] = [role.value for role in roles_node.elts]

    seed_roles = {user["username"]: [user["role"]] for user in seed["users"]}
    assert seed_roles == gateway_roles


def test_seed_references_dates_and_financial_totals_are_consistent():
    seed = _seed()
    customers = {item["code"] for item in seed["customers"]}
    services = {item["code"] for item in seed["services"]}
    contracts = {item["code"]: item for item in seed["contracts"]}

    _unique([user["username"] for user in seed["users"]], "usernames")
    _unique([item["code"] for item in seed["customers"]], "customer codes")
    _unique([item["code"] for item in seed["services"]], "service codes")
    _unique(list(contracts), "contract codes")

    for contract in contracts.values():
        assert contract["customer_code"] in customers
        assert date.fromisoformat(contract["effective_from"]) <= date.fromisoformat(
            contract["effective_to"]
        )

    appendix = seed["appendix"]
    assert appendix["contract_code"] in contracts

    versions_by_contract: dict[str, list[dict]] = {}
    for price_list in seed["price_lists"].values():
        assert price_list["contract_code"] in contracts
        start = date.fromisoformat(price_list["effective_from"])
        end = date.fromisoformat(price_list["effective_to"])
        assert start <= end
        assert all(item["service_code"] in services for item in price_list["items"])
        versions_by_contract.setdefault(price_list["contract_code"], []).append(price_list)

    for versions in versions_by_contract.values():
        ordered = sorted(versions, key=lambda item: item["effective_from"])
        for earlier, later in pairwise(ordered):
            assert date.fromisoformat(earlier["effective_to"]) < date.fromisoformat(
                later["effective_from"]
            )

    for price in seed["contract_service_prices"]:
        assert price["contract_code"] in contracts
        assert price["service_code"] in services
        assert Decimal(str(price["unit_price"])) >= 0

    for key in ("volumes_aug_2026", "volumes_sep_2026"):
        period_data = seed[key]
        assert period_data["contract_code"] in contracts
        for record in period_data["records"]:
            assert record["date"].startswith(period_data["period"])
            assert record["service_code"] in services
            assert Decimal(str(record["quantity"])) > 0

    billing = seed["billing_aug_2026"]
    assert billing["contract_code"] in contracts
    amounts = []
    for item in billing["items"]:
        assert item["service_code"] in services
        amount = Decimal(str(item["quantity"])) * Decimal(str(item["unit_price"]))
        assert amount == Decimal(str(item["amount"]))
        amounts.append(amount)
    assert sum(amounts) == Decimal(str(billing["total_before_tax"]))


def test_service_seed_calls_are_gated_by_demo_mode():
    service_main_paths = (
        "backend/services/contract-service/app/main.py",
        "backend/services/pricing-service/app/main.py",
        "backend/services/billing-service/app/main.py",
        "backend/services/operation-service/app/main.py",
    )
    seed_function_names = {
        "seed_demo_data",
        "seed_catalog",
        "seed_price_lists",
        "seed_operation_data",
    }

    for relative_path in service_main_paths:
        tree = ast.parse((ROOT / relative_path).read_text(encoding="utf-8"))
        gated_calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "run_demo_seeders"
            and node.args
            and isinstance(node.args[0], ast.Attribute)
            and isinstance(node.args[0].value, ast.Name)
            and node.args[0].value.id == "settings"
            and node.args[0].attr == "demo_mode"
        ]
        direct_seed_calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in seed_function_names
        ]
        assert gated_calls, f"{relative_path} must gate seeders on settings.demo_mode"
        assert not direct_seed_calls, f"{relative_path} must not call demo seed functions directly"


def test_gated_service_settings_expose_demo_mode():
    settings_paths = (
        "backend/services/pricing-service/app/core/config.py",
        "backend/services/operation-service/app/core/config.py",
    )
    for relative_path in settings_paths:
        tree = ast.parse((ROOT / relative_path).read_text(encoding="utf-8"))
        settings_class = next(
            node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings"
        )
        demo_mode_fields = [
            node
            for node in settings_class.body
            if isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "demo_mode"
        ]
        assert demo_mode_fields, f"{relative_path} must define the demo_mode setting"


def test_legacy_supplemental_billing_rate_is_demo_only():
    source = ast.parse(
        (ROOT / "backend/services/billing-service/app/services/billing_service.py").read_text(
            encoding="utf-8"
        )
    )
    method = next(
        node
        for node in ast.walk(source)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "_contract_service_prices"
    )
    demo_guard = any(
        isinstance(node, ast.If)
        and isinstance(node.test, ast.UnaryOp)
        and isinstance(node.test.op, ast.Not)
        and isinstance(node.test.operand, ast.Attribute)
        and isinstance(node.test.operand.value, ast.Name)
        and node.test.operand.value.id == "settings"
        and node.test.operand.attr == "demo_mode"
        for node in method.body
    )
    assert demo_guard, "Legacy fixture prices must be disabled when demo mode is false"
