import { apiBlobRequest, apiRequest } from '../client'
import type {
  ApiListResponse,
  CustomerShipmentDetail,
  CustomerShipmentPage,
  PublicShipmentTracking,
  ShipmentClaim,
  ShipmentDocument,
  LogisticsLocation,
  Period,
  QuoteRequest,
  ReeferDevice,
  ReeferDeviceProvisioned,
  ReeferReading,
  Shipment,
  ShipmentCustomerAccess,
  ShipmentDetail,
  ShipmentEvent,
  ShipmentIntegrations,
  ShipmentWeatherRisk,
  Volume,
} from '@/types/domain'

export const operationsApi = {
  listQuoteRequests: () =>
    apiRequest<ApiListResponse<QuoteRequest[]>>('/api/v1/operations/quote-requests'),
  createQuoteRequest: (payload: {
    origin_location_code: string
    destination_location_code: string
    transport_mode: Exclude<QuoteRequest['transport_mode'], 'NOT_SPECIFIED'>
    ready_date: string
    cargo_description: string
    package_count: number | null
    gross_weight_kg: number | null
    volume_cbm: number | null
    dangerous_goods_status: QuoteRequest['dangerous_goods_status']
    special_handling_instructions: string | null
  }) => apiRequest<ApiListResponse<QuoteRequest>>('/api/v1/operations/quote-requests', {
    method: 'POST', body: JSON.stringify(payload),
  }),
  updateQuoteRequest: (id: string, payload: {
    status: QuoteRequest['status']
    response_note?: string | null
  }) => apiRequest<ApiListResponse<QuoteRequest>>(
    `/api/v1/operations/quote-requests/${encodeURIComponent(id)}`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  ),
  publicTrack: (reference: string) =>
    apiRequest<ApiListResponse<PublicShipmentTracking>>(
      `/api/v1/public/tracking/${encodeURIComponent(reference)}`,
    ),
  listShipmentClaims: () =>
    apiRequest<ApiListResponse<ShipmentClaim[]>>('/api/v1/operations/shipments/claims'),
  createShipmentClaim: (shipmentId: string, payload: {
    claim_type: ShipmentClaim['claim_type']
    description: string
  }) => apiRequest<ApiListResponse<ShipmentClaim>>(
    `/api/v1/operations/shipments/${shipmentId}/claims`,
    { method: 'POST', body: JSON.stringify(payload) },
  ),
  updateShipmentClaim: (claimId: string, payload: {
    status: ShipmentClaim['status']
    resolution_note?: string | null
  }) => apiRequest<ApiListResponse<ShipmentClaim>>(
    `/api/v1/operations/shipments/claims/${claimId}`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  ),
  listShipmentDocuments: (shipmentId?: string) => {
    const query = shipmentId ? `?shipment_id=${encodeURIComponent(shipmentId)}` : ''
    return apiRequest<ApiListResponse<ShipmentDocument[]>>(
      `/api/v1/operations/shipments/documents${query}`,
    )
  },
  uploadShipmentDocument: (shipmentId: string, documentType: ShipmentDocument['document_type'], file: File) => {
    const form = new FormData()
    form.set('document_type', documentType)
    form.set('file', file)
    return apiRequest<ApiListResponse<ShipmentDocument>>(
      `/api/v1/operations/shipments/${shipmentId}/documents`,
      { method: 'POST', body: form },
    )
  },
  downloadShipmentDocument: (documentId: string) =>
    apiBlobRequest(`/api/v1/operations/shipments/documents/${documentId}/download`),
  getShipmentIntegrations: () =>
    apiRequest<ApiListResponse<ShipmentIntegrations>>('/api/v1/operations/shipments/integrations'),
  listLocations: (filters: { country_code?: string; q?: string; function?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined) params.set(key, String(value))
    }
    const query = params.toString()
    return apiRequest<ApiListResponse<LogisticsLocation[]>>(`/api/v1/operations/locations${query ? `?${query}` : ''}`)
  },
  listLocationsByCodes: async (codes: string[]) => {
    const uniqueCodes = [...new Set(codes)]
    const codeBatches = Array.from({ length: Math.ceil(uniqueCodes.length / 100) }, (_, index) =>
      uniqueCodes.slice(index * 100, (index + 1) * 100),
    )
    const responses = await Promise.all(codeBatches.map((batch) => {
      const query = new URLSearchParams({ codes: batch.join(',') })
      return apiRequest<ApiListResponse<LogisticsLocation[]>>(`/api/v1/operations/locations/lookup?${query}`)
    }))
    return { success: responses.every((response) => response.success), data: responses.flatMap((response) => response.data) }
  },
  listPeriods: () => apiRequest<ApiListResponse<Period[]>>('/api/v1/operations/periods'),
  createPeriod: (period: string) =>
    apiRequest<ApiListResponse<Period>>('/api/v1/operations/periods', {
      method: 'POST',
      body: JSON.stringify({ period }),
    }),
  lockPeriod: (period: string) =>
    apiRequest<ApiListResponse<Period>>(`/api/v1/operations/periods/${period}/lock`, { method: 'POST' }),
  listVolumes: (contractCode?: string, period?: string) => {
    const params = new URLSearchParams()
    if (contractCode) params.set('contract_code', contractCode)
    if (period) params.set('period', period)
    const q = params.toString()
    return apiRequest<ApiListResponse<Volume[]>>(`/api/v1/operations/volumes${q ? `?${q}` : ''}`)
  },
  createVolume: (payload: {
    contract_code: string
    service_code: string
    quantity: number
    record_date: string
    period: string
    location_code?: string | null
    origin_location_code?: string | null
    destination_location_code?: string | null
  }) =>
    apiRequest<ApiListResponse<Volume>>('/api/v1/operations/volumes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateVolume: (id: string, quantity: number) =>
    apiRequest<ApiListResponse<Volume>>(`/api/v1/operations/volumes/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ quantity }),
    }),
  listShipments: (filters: { q?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== '') params.set(key, String(value))
    }
    const query = params.toString()
    return apiRequest<ApiListResponse<Shipment[]>>(
      `/api/v1/operations/shipments${query ? `?${query}` : ''}`,
    )
  },
  getShipment: (id: string) =>
    apiRequest<ApiListResponse<ShipmentDetail>>(`/api/v1/operations/shipments/${id}`),
  getShipmentWeatherRisk: (id: string) =>
    apiRequest<ApiListResponse<ShipmentWeatherRisk>>(`/api/v1/operations/shipments/${id}/weather-risk`),
  listCustomerShipments: (filters: { q?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined) params.set(key, String(value))
    }
    const query = params.toString()
    return apiRequest<ApiListResponse<CustomerShipmentPage>>(
      `/api/v1/operations/shipments/customer${query ? `?${query}` : ''}`,
    )
  },
  getCustomerShipment: (id: string) =>
    apiRequest<ApiListResponse<CustomerShipmentDetail>>(`/api/v1/operations/shipments/customer/${id}`),
  createShipment: (payload: {
    shipment_reference: string
    carrier_name: string
    tracking_reference: string
    transport_mode: Shipment['transport_mode']
    customer_reference?: string | null
    origin_location_code: string
    destination_location_code: string
    planned_departure_at: string
    planned_arrival_at: string
    priority: 'STANDARD' | 'HIGH' | 'CRITICAL'
  }) =>
    apiRequest<ApiListResponse<Shipment>>('/api/v1/operations/shipments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  addShipmentEvent: (shipmentId: string, payload: {
    event_type: 'SHIPMENT' | 'TRANSPORT' | 'EQUIPMENT'
    event_classifier_code: 'ACT' | 'PLN' | 'EST'
    event_code: string
    milestone: ShipmentEvent['milestone']
    event_datetime: string
    event_location_code?: string | null
    description: string
    provider_event_id?: string | null
  }) =>
    apiRequest<ApiListResponse<ShipmentEvent>>(
      `/api/v1/operations/shipments/${shipmentId}/events`,
      { method: 'POST', body: JSON.stringify(payload) },
    ),
  syncFedexShipment: (shipmentId: string) =>
    apiRequest<ApiListResponse<{
      provider: 'FEDEX'
      events_received: number
      events_added: number
      estimated_arrival_at?: string | null
      synced_at: string
    }>>(`/api/v1/operations/shipments/${shipmentId}/sync`, { method: 'POST' }),
  updateShipmentCustomerAccess: (shipmentId: string, payload: {
    customer_user_id: string | null
    verification_note: string
  }) => apiRequest<ApiListResponse<Shipment>>(
    `/api/v1/operations/shipments/${shipmentId}/customer-access`,
    { method: 'PATCH', body: JSON.stringify(payload) },
  ),
  getShipmentCustomerAccess: (shipmentId: string) =>
    apiRequest<ApiListResponse<ShipmentCustomerAccess>>(
      `/api/v1/operations/shipments/${shipmentId}/customer-access`,
    ),
  listReeferReadings: (shipmentId: string) =>
    apiRequest<ApiListResponse<ReeferReading[]>>(
      `/api/v1/operations/shipments/${shipmentId}/reefer-readings?limit=50`,
    ),
  listReeferDevices: (shipmentId: string) =>
    apiRequest<ApiListResponse<ReeferDevice[]>>(
      `/api/v1/operations/shipments/${shipmentId}/reefer-devices`,
    ),
  provisionReeferDevice: (shipmentId: string, payload: {
    device_reference: string
    minimum_temperature_c: number
    maximum_temperature_c: number
  }) => apiRequest<ApiListResponse<ReeferDeviceProvisioned>>(
    `/api/v1/operations/shipments/${shipmentId}/reefer-devices`,
    { method: 'POST', body: JSON.stringify(payload) },
  ),
  rotateReeferDeviceToken: (shipmentId: string, deviceId: string) =>
    apiRequest<ApiListResponse<ReeferDeviceProvisioned>>(
      `/api/v1/operations/shipments/${shipmentId}/reefer-devices/${deviceId}/rotate`,
      { method: 'POST' },
    ),
  revokeReeferDeviceToken: (shipmentId: string, deviceId: string) =>
    apiRequest<ApiListResponse<ReeferDevice>>(
      `/api/v1/operations/shipments/${shipmentId}/reefer-devices/${deviceId}/revoke`,
      { method: 'POST' },
    ),
}
