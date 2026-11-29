export interface AdminUser {
  username: string
  full_name: string
  roles: string[]
}
export interface AdminWorkflowTemplateStep {
  step_num: number
  step_name: string
  assignee_role: string
  required: boolean
}
export interface AdminWorkflowTemplate {
  document_type: string
  name: string
  description?: string
  steps: AdminWorkflowTemplateStep[]
}
