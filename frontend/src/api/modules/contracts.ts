import { apiRequest } from '../client'
import type {
  ApiListResponse,
  Appendix,
  Contract,
} from '@/types/domain'

export const contractsApi = {
  list: (customerId?: string) => {
    const params = new URLSearchParams()
    if (customerId) params.set('customer_id', customerId)
    const query = params.toString()
    return apiRequest<ApiListResponse<Contract[]>>(
      `/api/v1/contracts${query ? `?${query}` : ''}`,
    )
  },
  get: (id: string) => apiRequest<ApiListResponse<Contract>>(`/api/v1/contracts/${id}`),
  patch: (id: string, payload: Partial<Contract>) =>
    apiRequest<ApiListResponse<Contract>>(`/api/v1/contracts/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  create: (payload: Record<string, unknown>) =>
    apiRequest<ApiListResponse<Contract>>('/api/v1/contracts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submit: (id: string) =>
    apiRequest<ApiListResponse<Contract>>(`/api/v1/contracts/${id}/submit`, { method: 'POST' }),
  addAttachment: (id: string) =>
    apiRequest<ApiListResponse<{ id: string; file_name: string }>>(`/api/v1/contracts/${id}/attachments`, {
      method: 'POST',
      body: JSON.stringify({ file_name: 'contract.pdf', file_url: 'minio://contracts/demo.pdf' }),
    }),
  listAppendices: (contractId: string) =>
    apiRequest<ApiListResponse<Appendix[]>>(`/api/v1/contracts/${contractId}/appendices`),
  createAppendix: (payload: {
    code: string
    contract_id: string
    title: string
    change_summary?: string
    effective_date: string
  }) =>
    apiRequest<ApiListResponse<Appendix>>('/api/v1/contracts/appendices', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  submitAppendix: (appendixId: string) =>
    apiRequest<ApiListResponse<Appendix>>(`/api/v1/contracts/appendices/${appendixId}/submit`, {
      method: 'POST',
    }),
  getAppendix: (appendixId: string) =>
    apiRequest<ApiListResponse<Appendix>>(`/api/v1/contracts/appendices/${appendixId}`),
}
