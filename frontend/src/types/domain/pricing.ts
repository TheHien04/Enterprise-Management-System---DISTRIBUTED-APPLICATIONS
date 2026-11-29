export interface PriceListItem {
  id: string
  service_code: string
  unit_price: number
}
export interface PriceList {
  id: string
  contract_code: string
  version: string
  effective_from: string
  effective_to: string
  status: string
  items?: PriceListItem[]
}
export interface ServiceCatalogItem {
  id: string
  code: string
  name: string
  unit: string
}
export interface PriceListCompareRow {
  service_code: string
  price_a: number | null
  price_b: number | null
  delta: number | null
}
