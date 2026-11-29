import type { Contract } from './contracts'

export interface Customer {
  id: string
  code: string
  name: string
  tax_code?: string | null
  address?: string | null
  representative?: string | null
  contact_email?: string | null
  contact_phone?: string | null
  customer_type?: string | null
  status: string
}
export interface CustomerOverview {
  customer: Customer
  contracts: Contract[]
  contract_codes: string[]
  price_list_count: number
  billing_sheet_count: number
}
