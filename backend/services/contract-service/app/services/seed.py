from datetime import date

from udpt_common.config_loader import load_json_config

from app.models.entities import Contract, ContractAppendix, ContractAttachment, Customer
from app.repositories.customer_repo import (
    AppendixRepository,
    ContractRepository,
    CustomerRepository,
)

LEGACY_DEMO_CUSTOMERS = {
    ("KH0001", "Samsung Electronics HCMC", "0312345678"): "Northstar Freight Systems",
    ("KH0002", "Vinamilk", "0300588569"): "Bluewave Consumer Goods",
    ("KH0003", "Thaco Logistics", "4000123456"): "Mekong Gateway Logistics",
    ("KH0004", "Nestle Viet Nam", "0302012345"): "Orchid Retail Distribution",
    ("KH0005", "Intel Products Vietnam", "0309876543"): "Eastgate Industrial Components",
}


async def seed_demo_data(session):
    customer_repo = CustomerRepository(session)
    contract_repo = ContractRepository(session)
    appendix_repo = AppendixRepository(session)
    seed = load_json_config("seed_data.json")

    existing_customers = await customer_repo.list_all()
    for customer in existing_customers:
        legacy_name = LEGACY_DEMO_CUSTOMERS.get(
            (customer.code, customer.name, customer.tax_code or "")
        )
        if legacy_name:
            # Exact match to the old synthetic fixture only; do not rewrite customer-owned data.
            customer.name = legacy_name
            customer.tax_code = None

    if not existing_customers:
        for item in seed.get("customers", []):
            await customer_repo.add(
                Customer(
                    code=item["code"],
                    name=item["name"],
                    tax_code=item.get("tax_code"),
                    customer_type=item.get("type"),
                    status=item.get("status", "ACTIVE"),
                )
            )

    customers = {c.code: c for c in await customer_repo.list_all()}
    for item in seed.get("contracts", []):
        existing = await contract_repo.get_by_code(item["code"])
        if existing:
            legacy_title = f"Hop dong {item['code']}"
            if existing.title == legacy_title:
                existing.title = item.get("title", f"Logistics Services Agreement {item['code']}")
            if item["code"] == "HD2026001":
                existing.status = "ACTIVE"
            continue
        customer = customers.get(item["customer_code"])
        if not customer:
            continue
        status = "ACTIVE" if item["code"] == "HD2026001" else "DRAFT"
        await contract_repo.add(
            Contract(
                code=item["code"],
                customer_id=customer.id,
                title=item.get("title", f"Logistics Services Agreement {item['code']}"),
                effective_from=date.fromisoformat(item["effective_from"]),
                effective_to=date.fromisoformat(item["effective_to"]),
                total_value=item.get("total_value", 0),
                status=status,
            )
        )

    appendix_seed = seed.get("appendix")
    if appendix_seed:
        contract = await contract_repo.get_by_code(appendix_seed["contract_code"])
        if contract:
            appendices = await appendix_repo.list_by_contract(contract.id)
            existing_appendix = next((a for a in appendices if a.code == "PL001"), None)
            if existing_appendix:
                if existing_appendix.title == "Phu luc dieu chinh gia luu kho":
                    existing_appendix.title = appendix_seed.get(
                        "title", "Warehouse Storage Rate Adjustment"
                    )
                if (
                    existing_appendix.change_summary
                    == "Dieu chinh don gia luu kho theo phu luc PL001"
                ):
                    existing_appendix.change_summary = appendix_seed.get(
                        "change_summary",
                        "Adjust the warehouse storage unit rate under appendix PL001.",
                    )
            else:
                await appendix_repo.add(
                    ContractAppendix(
                        code="PL001",
                        contract_id=contract.id,
                        title=appendix_seed.get("title", "Warehouse Storage Rate Adjustment"),
                        change_summary=appendix_seed.get(
                            "change_summary",
                            "Adjust the warehouse storage unit rate under appendix PL001.",
                        ),
                        effective_date=date.fromisoformat(appendix_seed["effective_date"]),
                        status="EFFECTIVE",
                        field_name=appendix_seed.get("field_name"),
                        before_value=appendix_seed.get("before_value"),
                        after_value=appendix_seed.get("after_value"),
                    )
                )
            contract = await contract_repo.get_by_id(contract.id)
            if contract and not contract.attachments:
                session = contract_repo.session
                session.add(
                    ContractAttachment(
                        contract_id=contract.id,
                        file_name="HD2026001-hop-dong.pdf",
                        file_url="minio://contracts/HD2026001/hop-dong.pdf",
                    )
                )
                await session.flush()
