import { apiRequest } from '../client'
import type {
  ApiListResponse,
  CustomerShipment,
  CustomerShipmentDetail,
  LogisticsLocation,
  Period,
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
  listCustomerShipments: () =>
    apiRequest<ApiListResponse<CustomerShipment[]>>('/api/v1/operations/shipments/customer'),
  getCustomerShipment: (id: string) =>
    apiRequest<ApiListResponse<CustomerShipmentDetail>>(`/api/v1/operations/shipments/customer/${id}`),
  createShipment: (payload: {
    shipment_reference: string
    carrier_name: string
    tracking_reference: string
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
