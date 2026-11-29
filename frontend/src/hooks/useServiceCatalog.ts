import { useMemo } from 'react'
import { pricingApi } from '@/api/modules'
import { useAsync } from '@/hooks/useAsync'
import type { ServiceCatalogItem } from '@/types/domain'

export default function useServiceCatalog() {
  const catalog = useAsync(async () => (await pricingApi.listCatalog()).data, [])
  const byCode = useMemo(
    () => new Map((catalog.data ?? []).map((service) => [service.code, service])),
    [catalog.data],
  )

  return {
    services: catalog.data ?? [] as ServiceCatalogItem[],
    byCode,
    error: catalog.error,
    loading: catalog.loading,
  }
}
