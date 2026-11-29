from udpt_common.audit_helper import log_audit
from udpt_common.config_loader import load_json_config
from udpt_common.exceptions import ConflictError

from app.core.config import settings
from app.models.entities import ServiceCatalog
from app.repositories.catalog_repo import ServiceCatalogRepository
from app.schemas.catalog import ServiceCatalogCreate


class CatalogService:
    def __init__(self, repo: ServiceCatalogRepository):
        self.repo = repo

    async def list_services(self):
        return await self.repo.list_all()

    async def create_service(self, payload: ServiceCatalogCreate, actor_id: str = "system"):
        if await self.repo.get_by_code(payload.code):
            raise ConflictError(f"Service code already exists: {payload.code}")
        service = ServiceCatalog(**payload.model_dump())
        service = await self.repo.add(service)
        await log_audit(
            service_name="pricing-service",
            entity_type="SERVICE_CATALOG",
            entity_id=str(service.id),
            action="CREATE",
            actor_id=actor_id,
            after_state={"code": service.code, "name": service.name, "unit": service.unit},
            audit_service_url=settings.audit_service_url,
        )
        return service


async def seed_catalog(session):
    repo = ServiceCatalogRepository(session)
    existing_services = await repo.list_all()
    seed = load_json_config("seed_data.json")
    seed_items = {item["code"]: item for item in seed.get("services", [])}

    if existing_services:
        # Update only the known legacy demo labels; preserve any user-managed catalog edits.
        legacy_labels = {
            "DV001": ("Boc xep Container 20ft", "Container"),
            "DV002": ("Boc xep Container 40ft", "Container"),
            "DV003": ("Luu kho", "Ngay"),
            "DV004": ("Van chuyen noi dia", "Chuyen"),
            "DV005": ("Kiem dem hang hoa", "Lo hang"),
            "DV006": ("Nang ha Container", "Lan"),
        }
        for service in existing_services:
            seed_item = seed_items.get(service.code)
            legacy_name, legacy_unit = legacy_labels.get(service.code, (None, None))
            if not seed_item:
                continue
            if service.name == legacy_name:
                service.name = seed_item["name"]
            if service.unit == legacy_unit:
                service.unit = seed_item["unit"]
        return

    for item in seed.get("services", []):
        await repo.add(ServiceCatalog(code=item["code"], name=item["name"], unit=item["unit"]))
