export type ShipmentPriority = 'STANDARD' | 'HIGH' | 'CRITICAL'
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
