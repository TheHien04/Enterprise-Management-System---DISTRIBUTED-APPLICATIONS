export type ShipmentPriority = 'STANDARD' | 'HIGH' | 'CRITICAL'
export type TransportMode = 'ROAD' | 'RAIL' | 'SEA' | 'AIR' | 'MULTIMODAL' | 'NOT_SPECIFIED'
export type ShipmentStatus = 'PLANNED' | 'IN_TRANSIT' | 'DELIVERED' | 'EXCEPTION' | 'CANCELLED'
export type ShipmentRisk = 'ON_TRACK' | 'WATCH' | 'LATE' | 'EXCEPTION' | 'DELIVERED'
export type ShipmentMilestone =
  | 'BOOKED'
  | 'PICKED_UP'
  | 'DEPARTED'
  | 'ARRIVED'
  | 'DELIVERED'
  | 'EXCEPTION'
  | 'CUSTOMS_HOLD'
  | 'CANCELLED'
  | 'OTHER'
export interface Shipment {
  id: string
  shipment_reference: string
  carrier_name: string
  tracking_reference: string
  transport_mode: TransportMode
  customer_reference?: string | null
  origin_location_code: string
  destination_location_code: string
  planned_departure_at: string
  planned_arrival_at: string
  priority: ShipmentPriority
  status: ShipmentStatus
  risk_level: ShipmentRisk
  risk_reason: string
  estimated_arrival_at?: string | null
  estimated_arrival_source?: string | null
  last_event_at?: string | null
  last_event_code?: string | null
  event_count: number
  created_by?: string
  created_at?: string
}
export interface ShipmentEvent {
  id: string
  shipment_id: string
  event_type: 'SHIPMENT' | 'TRANSPORT' | 'EQUIPMENT'
  event_classifier_code: 'ACT' | 'PLN' | 'EST'
  event_code: string
  milestone: ShipmentMilestone
  event_datetime: string
  event_location_code?: string | null
  description: string
  source_provider: string
  provider_event_id?: string | null
  created_by: string
  created_at: string
}
export interface ShipmentDetail {
  shipment: Shipment
  events: ShipmentEvent[]
}
export interface ShipmentIntegrations {
  fedex_enabled: boolean
  fedex_environment: 'sandbox' | 'production'
  synchronization_mode: 'operator-triggered'
}
export interface PublicShipmentTracking {
  shipment_reference: string
  tracking_reference: string
  carrier_name: string
  transport_mode: TransportMode
  origin_location_code: string
  destination_location_code: string
  status: ShipmentStatus
  risk_level: ShipmentRisk
  planned_arrival_at: string
  estimated_arrival_at?: string | null
  last_milestone?: ShipmentMilestone | null
  last_event_at?: string | null
  last_event_location_code?: string | null
}
export interface ShipmentClaim {
  id: string
  shipment_id: string
  shipment_reference: string
  claim_type: 'DAMAGE' | 'DELAY' | 'MISSING' | 'DOCUMENT' | 'OTHER'
  status: 'OPEN' | 'UNDER_REVIEW' | 'NEED_INFORMATION' | 'RESOLVED' | 'REJECTED'
  description: string
  resolution_note?: string | null
  created_at: string
  updated_at: string
}
export interface ShipmentDocument {
  id: string
  shipment_id: string
  shipment_reference: string
  document_type: 'COMMERCIAL_INVOICE' | 'PACKING_LIST' | 'BILL_OF_LADING' | 'PROOF_OF_DELIVERY' | 'OTHER'
  file_name: string
  content_type: 'application/pdf'
  size_bytes: number
  created_at: string
}
export interface ShipmentWeatherRisk {
  provider: 'OPEN_METEO'
  forecast_target_at: string
  target_source: 'CARRIER_ETA' | 'PLANNED_ARRIVAL'
  sampled_at: string | null
  weather_code: number | null
  precipitation_probability_pct: number | null
  precipitation_mm: number | null
  wind_speed_kmh: number | null
  wind_gusts_kmh: number | null
  risk_level: 'LOW' | 'ELEVATED' | 'SEVERE' | 'UNKNOWN'
  risk_reasons: string[]
  scope_note: string
}
export interface ShipmentCustomerAccess {
  customer_user_id: string | null
}
export type CustomerShipment = Omit<Shipment, 'customer_reference' | 'customer_user_id' | 'created_by' | 'created_at'>
export interface CustomerShipmentPage {
  items: CustomerShipment[]
  limit: number
  offset: number
  has_more: boolean
  next_offset: number | null
}
export type CustomerShipmentEvent = Pick<ShipmentEvent,
  'id' | 'event_type' | 'event_classifier_code' | 'event_code' | 'milestone' | 'event_datetime' | 'event_location_code' | 'description'
>
export interface CustomerShipmentDetail {
  shipment: CustomerShipment
  events: CustomerShipmentEvent[]
}
export interface ReeferReading {
  id: string
  shipment_id: string
  device_id: string
  source_event_id: string
  temperature_c: number
  humidity_pct?: number | null
  observed_at: string
  received_at: string
  minimum_temperature_c: number
  maximum_temperature_c: number
  within_range: boolean
}
export interface ReeferDeviceProvisioned {
  device: ReeferDevice
  token: string
  webhook_path: string
  token_displayed_once: boolean
}
export interface ReeferDevice {
  id: string
  shipment_id: string
  device_reference: string
  minimum_temperature_c: number
  maximum_temperature_c: number
  active: boolean
  created_at: string
  last_seen_at?: string | null
}

export type QuoteRequestStatus = 'NEW' | 'UNDER_REVIEW' | 'RESPONDED' | 'CLOSED'
export interface QuoteRequest {
  id: string
  customer_id: string | null
  company_name: string
  customer_verified: boolean
  origin_location_code: string
  destination_location_code: string
  transport_mode: Exclude<TransportMode, 'NOT_SPECIFIED'>
  ready_date: string
  cargo_description: string
  package_count: number | null
  gross_weight_kg: number | null
  volume_cbm: number | null
  dangerous_goods_status: 'YES' | 'NO' | 'UNKNOWN'
  special_handling_instructions: string | null
  status: QuoteRequestStatus
  response_note?: string | null
  created_at: string
  updated_at: string
}
