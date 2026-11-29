import { apiRequest } from '../client'
import type {
  ApiListResponse,
  AuditLog,
} from '@/types/domain'

export const auditApi = {
  list: (entityType?: string, entityId?: string) => {
    const params = new URLSearchParams()
    if (entityType) params.set('entity_type', entityType)
    if (entityId) params.set('entity_id', entityId)
    const q = params.toString()
    return apiRequest<ApiListResponse<AuditLog[]>>(`/api/v1/audit${q ? `?${q}` : ''}`)
  },
}
