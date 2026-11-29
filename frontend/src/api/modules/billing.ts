import { apiRequest } from '../client'
import type {
  ApiListResponse,
  BillingAdjustment,
  BillingSheet,
} from '@/types/domain'

export const billingApi = {
  list: (contractCode?: string, period?: string) => {
    const params = new URLSearchParams()
    if (contractCode) params.set('contract_code', contractCode)
    if (period) params.set('period', period)
    const q = params.toString()
    return apiRequest<ApiListResponse<BillingSheet[]>>(`/api/v1/billing/billing-sheets${q ? `?${q}` : ''}`)
  },
  get: (id: string) => apiRequest<ApiListResponse<BillingSheet>>(`/api/v1/billing/billing-sheets/${id}`),
  generate: (contractCode: string, period: string, taxRate = 0) =>
    apiRequest<ApiListResponse<BillingSheet>>(
      `/api/v1/billing/billing-sheets/generate?contract_code=${encodeURIComponent(contractCode)}&period=${encodeURIComponent(period)}&tax_rate=${taxRate}`,
      { method: 'POST' },
    ),
  reconcile: (id: string) =>
    apiRequest<ApiListResponse<BillingSheet>>(`/api/v1/billing/billing-sheets/${id}/reconcile`, { method: 'POST' }),
  submit: (id: string) =>
    apiRequest<ApiListResponse<BillingSheet>>(`/api/v1/billing/billing-sheets/${id}/submit`, { method: 'POST' }),
  sendEsign: (id: string) =>
    apiRequest<ApiListResponse<BillingSheet>>(`/api/v1/billing/billing-sheets/${id}/send-esign`, { method: 'POST' }),
  completeEsign: (id: string, success = true) =>
    apiRequest<ApiListResponse<BillingSheet>>(
      `/api/v1/billing/billing-sheets/${id}/complete-esign?success=${success}`,
      { method: 'POST' },
    ),
  publish: (id: string) =>
    apiRequest<ApiListResponse<BillingSheet>>(`/api/v1/billing/billing-sheets/${id}/publish`, { method: 'POST' }),
  listAdjustments: (sheetId: string) =>
    apiRequest<ApiListResponse<BillingAdjustment[]>>(
      `/api/v1/billing/billing-sheets/${sheetId}/adjustments`,
    ),
  addAdjustment: (sheetId: string, payload: { amount: number; reason: string }) =>
    apiRequest<ApiListResponse<BillingAdjustment>>(
      `/api/v1/billing/billing-sheets/${sheetId}/adjustments`,
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  deleteAdjustment: (sheetId: string, adjustmentId: string) =>
    apiRequest<ApiListResponse<{ id: string }>>(
      `/api/v1/billing/billing-sheets/${sheetId}/adjustments/${adjustmentId}`,
      { method: 'DELETE' },
    ),
}
