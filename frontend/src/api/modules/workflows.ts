import { apiRequest } from '../client'
import type {
  ApiListResponse,
  WorkflowHistoryLog,
  WorkflowItem,
  WorkflowProgress,
  WorkflowStatusDelivery,
} from '@/types/domain'

export const workflowsApi = {
  inbox: (role: string) =>
    apiRequest<ApiListResponse<WorkflowItem[]>>(`/api/v1/workflows/inbox?role=${encodeURIComponent(role)}`),
  documentHistory: (documentType: string, documentId: string) =>
    apiRequest<ApiListResponse<WorkflowHistoryLog[]>>(
      `/api/v1/workflows/document/${documentType}/${documentId}/history`,
    ),
  approve: (id: string, comment?: string, version?: number) => {
    const q = version != null ? `?version=${version}` : ''
    return apiRequest<ApiListResponse<WorkflowItem>>(`/api/v1/workflows/${id}/approve${q}`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    })
  },
  reject: (id: string, comment?: string, version?: number) => {
    const q = version != null ? `?version=${version}` : ''
    return apiRequest<ApiListResponse<WorkflowItem>>(`/api/v1/workflows/${id}/reject${q}`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    })
  },
  get: (id: string) =>
    apiRequest<ApiListResponse<WorkflowProgress>>(`/api/v1/workflows/${id}`),
  requestRevision: (id: string, comment?: string, version?: number) => {
    const q = version != null ? `?version=${version}` : ''
    return apiRequest<ApiListResponse<WorkflowItem>>(`/api/v1/workflows/${id}/request-revision${q}`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    })
  },
  listStatusDeliveries: (status = 'DEAD_LETTER') =>
    apiRequest<ApiListResponse<WorkflowStatusDelivery[]>>(
      `/api/v1/workflows/outbox/status-deliveries?status=${encodeURIComponent(status)}&limit=50`,
    ),
  replayStatusDelivery: (id: string) =>
    apiRequest<ApiListResponse<{ id: string; status: WorkflowStatusDelivery['status'] }>>(
      `/api/v1/workflows/outbox/status-deliveries/${encodeURIComponent(id)}/replay`,
      { method: 'POST' },
    ),
}
