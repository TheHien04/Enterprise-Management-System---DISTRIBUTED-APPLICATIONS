import { apiRequest } from '../client'
import type {
  ApiListResponse,
  NotificationItem,
} from '@/types/domain'

export const notificationsApi = {
  list: (userId: string) =>
    apiRequest<ApiListResponse<NotificationItem[]>>(
      `/api/v1/notifications?user_id=${encodeURIComponent(userId)}`,
    ),
  markRead: (id: string) =>
    apiRequest<ApiListResponse<NotificationItem>>(`/api/v1/notifications/${id}/read`, { method: 'PATCH' }),
}
