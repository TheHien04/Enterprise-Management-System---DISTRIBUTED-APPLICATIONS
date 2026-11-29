import { apiRequest } from '../client'
import type {
  AdminUser,
  AdminWorkflowTemplate,
  ApiListResponse,
} from '@/types/domain'

export const adminApi = {
  listUsers: () => apiRequest<ApiListResponse<AdminUser[]>>('/api/v1/admin/users'),
  listRoles: () => apiRequest<ApiListResponse<string[]>>('/api/v1/admin/roles'),
  listWorkflowTemplates: () =>
    apiRequest<ApiListResponse<AdminWorkflowTemplate[]>>('/api/v1/admin/workflow-templates'),
}
