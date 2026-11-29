export interface BillingSheetItem {
  id: string
  service_code: string
  quantity: number
  unit_price: number
  snapshot_unit_price: number
  amount: number
}
export interface BillingAdjustment {
  id: string
  billing_sheet_id: string
  adjustment_type: string
  service_code?: string | null
  quantity_delta: number
  amount_delta: number
  reason: string
  created_by: string
  created_at?: string
}
export interface BillingSheet {
  id: string
  contract_code: string
  period: string
  tax_rate: number
  subtotal: number
  tax_amount: number
  total: number
  approval_status: string
  signing_status: string
  issuance_status: string
  items?: BillingSheetItem[]
}
