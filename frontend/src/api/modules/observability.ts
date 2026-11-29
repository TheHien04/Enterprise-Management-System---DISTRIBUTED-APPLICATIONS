import { apiRequest } from '../client'
import type {
  ApiListResponse,
  ObservabilityOverview,
} from '@/types/domain'

export const observabilityApi = {
  overview: () =>
    apiRequest<ApiListResponse<ObservabilityOverview>>('/api/v1/observability/overview'),
}
