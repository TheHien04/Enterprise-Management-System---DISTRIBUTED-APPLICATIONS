import { apiRequest } from '../client'
import type {
  ApiListResponse,
  NotificationItem,
  NotificationPreferences,
} from '@/types/domain'

export const notificationsApi = {
  list: (userId: string) =>
    apiRequest<ApiListResponse<NotificationItem[]>>(
      `/api/v1/notifications?user_id=${encodeURIComponent(userId)}`,
    ),
  markRead: (id: string) =>
    apiRequest<ApiListResponse<NotificationItem>>(`/api/v1/notifications/${id}/read`, { method: 'PATCH' }),
  getPreferences: () =>
    apiRequest<ApiListResponse<NotificationPreferences>>('/api/v1/notifications/preferences'),
  updatePreferences: (payload: NotificationPreferences) =>
    apiRequest<ApiListResponse<NotificationPreferences>>('/api/v1/notifications/preferences', {
      method: 'PATCH',
      body: JSON.stringify({ customer_shipment_updates_enabled: payload.customer_shipment_updates_enabled }),
    }),
}
