import { apiRequest } from '../client'
import type {
  ApiListResponse,
  Customer,
  CustomerOverview,
} from '@/types/domain'

export const customersApi = {
  list: () => apiRequest<ApiListResponse<Customer[]>>('/api/v1/customers'),
  overview: (id: string) =>
    apiRequest<ApiListResponse<CustomerOverview>>(`/api/v1/customers/${id}/overview`),
  create: (payload: Partial<Customer> & { code: string; name: string }) =>
    apiRequest<ApiListResponse<Customer>>('/api/v1/customers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  suspend: (id: string) =>
    apiRequest<ApiListResponse<Customer>>(`/api/v1/customers/${id}/suspend`, { method: 'POST' }),
  patch: (id: string, payload: Partial<Customer>) =>
    apiRequest<ApiListResponse<Customer>>(`/api/v1/customers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
}
