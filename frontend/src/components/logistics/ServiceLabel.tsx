import type { ServiceCatalogItem } from '@/types/domain'
import './ServiceLabel.css'

export default function ServiceLabel({
  code,
  services,
}: {
  code: string
  services: Map<string, ServiceCatalogItem>
}) {
  const service = services.get(code)

  return (
    <span className="logistics-service-label">
      <strong>{service?.name ?? code}</strong>
      <small>{service ? `${code} · unit: ${service.unit.toLowerCase()}` : code}</small>
    </span>
  )
}
