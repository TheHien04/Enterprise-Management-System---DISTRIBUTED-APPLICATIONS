export interface AuditLog {
  id: string
  entity_type: string
  entity_id: string
  action: string
  actor_id: string
  before_state?: Record<string, unknown> | string | null
  after_state?: Record<string, unknown> | string | null
  note?: string | null
  created_at: string
}
