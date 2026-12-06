export interface NotificationItem {
  id: string
  user_id: string
  title: string
  body: string
  read: boolean
  event_type: string
  reference_id?: string | null
}

export interface NotificationPreferences {
  customer_shipment_updates_enabled: boolean
  updated_at?: string | null
}
