import { apiRequest } from '../client'
import type {
  ApiListResponse,
  PriceList,
  PriceListCompareRow,
  ServiceCatalogItem,
} from '@/types/domain'

export const pricingApi = {
  listPriceLists: (contractCode?: string) => {
    const q = contractCode ? `?contract_code=${encodeURIComponent(contractCode)}` : ''
    return apiRequest<ApiListResponse<PriceList[]>>(`/api/v1/pricing/price-lists${q}`)
  },
  getPriceList: (id: string) =>
    apiRequest<ApiListResponse<PriceList>>(`/api/v1/pricing/price-lists/${id}`),
  createPriceList: (payload: {
    contract_code: string
    version: string
    effective_from: string
    effective_to: string
    items: { service_code: string; unit_price: number }[]
  }) =>
    apiRequest<ApiListResponse<PriceList>>('/api/v1/pricing/price-lists', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitPriceList: (id: string) =>
    apiRequest<ApiListResponse<PriceList>>(`/api/v1/pricing/price-lists/${id}/submit`, { method: 'POST' }),
  updatePriceList: (
    id: string,
    payload: {
      version?: string
      effective_from?: string
      effective_to?: string
      items?: { service_code: string; unit_price: number }[]
    },
  ) =>
    apiRequest<ApiListResponse<PriceList>>(`/api/v1/pricing/price-lists/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  comparePriceLists: async (idA: string, idB: string) => {
    const [resA, resB] = await Promise.all([
      apiRequest<ApiListResponse<PriceList>>(`/api/v1/pricing/price-lists/${idA}`),
      apiRequest<ApiListResponse<PriceList>>(`/api/v1/pricing/price-lists/${idB}`),
    ])
    const listA = resA.data
    const listB = resB.data
    const codes = new Set([
      ...(listA.items ?? []).map((i) => i.service_code),
      ...(listB.items ?? []).map((i) => i.service_code),
    ])
    const rows: PriceListCompareRow[] = [...codes].sort().map((code) => {
      const itemA = listA.items?.find((i) => i.service_code === code)
      const itemB = listB.items?.find((i) => i.service_code === code)
      const priceA = itemA?.unit_price ?? null
      const priceB = itemB?.unit_price ?? null
      return {
        service_code: code,
        price_a: priceA,
        price_b: priceB,
        delta: priceA != null && priceB != null ? priceB - priceA : null,
      }
    })
    return { listA, listB, rows }
  },
  listCatalog: () => apiRequest<ApiListResponse<ServiceCatalogItem[]>>('/api/v1/pricing/catalog/services'),
}
