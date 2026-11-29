export interface ApiListResponse<T> {
  success: boolean
  data: T
  message?: string
}
