import { describe, expect, it } from 'vitest'
import { defaultHomePath } from './rbac'
import type { UserRole } from '@/types/auth'

function hasRoles(...roles: UserRole[]) {
  return (...wanted: UserRole[]) => roles.some((role) => wanted.includes(role))
}

describe('defaultHomePath', () => {
  it.each([
    'SALES_STAFF',
    'SALES_MANAGER',
    'LEGAL',
    'ACCOUNTING',
    'OPERATIONS',
    'DIRECTOR',
    'ADMIN',
  ] as UserRole[])('starts internal role %s on the workspace overview', (role) => {
    expect(defaultHomePath(hasRoles(role))).toBe('/dashboard')
  })

  it('keeps customers on their shipment portal', () => {
    expect(defaultHomePath(hasRoles('CUSTOMER'))).toBe('/shipments')
  })
})
