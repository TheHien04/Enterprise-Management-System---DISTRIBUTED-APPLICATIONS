export interface NotificationItem {
  id: string
  user_id: string
  title: string
  body: string
  read: boolean
  event_type: string
  reference_id?: string | null
}
