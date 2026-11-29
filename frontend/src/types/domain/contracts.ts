export interface Contract {
  id: string
  code: string
  customer_id: string
  customer_code?: string | null
  customer_name?: string | null
  title: string
  effective_from: string
  effective_to: string
  total_value: number
  payment_terms?: string | null
  service_terms?: string | null
  status: string
  current_assignee_role?: string | null
  workflow_id?: string | null
}
export interface Appendix {
  id: string
  code: string
  contract_id: string
  title: string
  change_summary?: string | null
  effective_date: string
  status: string
  workflow_id?: string | null
}
