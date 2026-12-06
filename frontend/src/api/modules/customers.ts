import { apiRequest } from '../client'
import type {
  ApiListResponse,
  Customer,
  CustomerOverview,
} from '@/types/domain'

export interface CustomerPortalAccount {
  id: string
  customer_id: string
  oidc_subject: string
  active: boolean
  verified_by: string
  verification_note: string
  verified_at: string
  revoked_at: string | null
}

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
  portalAccounts: (id: string) =>
    apiRequest<ApiListResponse<CustomerPortalAccount[]>>(`/api/v1/customers/${id}/portal-accounts`),
  linkPortalAccount: (id: string, payload: { oidc_subject: string; verification_note: string }) =>
    apiRequest<ApiListResponse<CustomerPortalAccount>>(`/api/v1/customers/${id}/portal-accounts`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  revokePortalAccount: (id: string, accountId: string) =>
    apiRequest<ApiListResponse<CustomerPortalAccount>>(
      `/api/v1/customers/${id}/portal-accounts/${accountId}`,
      { method: 'DELETE' },
    ),
}
