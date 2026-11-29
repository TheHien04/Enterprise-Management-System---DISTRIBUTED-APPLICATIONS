export interface Period {
  id: string
  period: string
  status: string
}
export interface Volume {
  id: string
  contract_code: string
  service_code: string
  quantity: number
  record_date: string
  period: string
  location_code?: string | null
  origin_location_code?: string | null
  destination_location_code?: string | null
}
export interface LogisticsLocation {
  code: string
  country_code: string
  country_name: string
  name: string
  name_ascii: string
  subdivision: string
  functions: string
  status: string
  iata_code: string
  source_release: string
}
