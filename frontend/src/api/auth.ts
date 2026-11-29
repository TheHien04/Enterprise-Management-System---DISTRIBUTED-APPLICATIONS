import { apiRequest } from './client'
import type { AuthSessionResponse, LoginResponse } from '@/types/auth'

export async function login(username: string, password: string) {
  return apiRequest<LoginResponse>('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export async function checkGatewayHealth() {
  return apiRequest<{ status: string; service: string }>('/health')
}

export async function getCurrentSession() {
  return apiRequest<AuthSessionResponse>('/api/v1/auth/session')
}
