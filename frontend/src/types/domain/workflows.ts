export interface WorkflowItem {
  id: string
  document_type: string
  document_id: string
  definition_name: string
  status: string
  current_step_num: number
  current_assignee_role?: string | null
  current_assignee_user_id?: string | null
  submitted_by: string
  version?: number
  created_at?: string | null
  updated_at?: string | null
}
export interface WorkflowHistoryLog {
  step_num: number
  action: string
  actor_id: string
  actor_role: string
  comment?: string | null
  created_at: string
}
export interface WorkflowProgress {
  workflow: WorkflowItem
  completed_steps: number[]
  remaining_steps: Record<string, unknown>[]
  current_step?: Record<string, unknown> | null
}

export type WorkflowDeliveryStatus = 'PENDING' | 'PROCESSING' | 'DELIVERED' | 'DEAD_LETTER'

export interface WorkflowStatusDelivery {
  id: string
  workflow_id: string
  workflow_version: number
  document_type: string
  document_id: string
  workflow_status: string
  status: WorkflowDeliveryStatus
  attempts: number
  last_error_type?: string | null
  created_at?: string | null
  delivered_at?: string | null
}
