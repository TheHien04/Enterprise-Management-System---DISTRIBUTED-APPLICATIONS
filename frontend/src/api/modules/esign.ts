import { apiRequest } from '../client'
import type {
  ApiListResponse,
  EsignSession,
} from '@/types/domain'

export const esignApi = {
  startSession: (payload: { document_type: string; document_id: string }) =>
    apiRequest<ApiListResponse<EsignSession>>('/api/v1/esign/signing-sessions/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getSession: (id: string) =>
    apiRequest<ApiListResponse<EsignSession>>(`/api/v1/esign/signing-sessions/${id}`),
  completeSession: (id: string, success = true) =>
    apiRequest<ApiListResponse<EsignSession>>(`/api/v1/esign/signing-sessions/${id}/complete`, {
      method: 'POST',
      body: JSON.stringify({ success }),
    }),
}
