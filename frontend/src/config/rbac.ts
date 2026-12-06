import type { MessageKey } from '@/i18n/messages'
import type { UserRole } from '@/types/auth'

/** Empty roles = all authenticated users. */
export type RouteAccess = Partial<Record<UserRole, true>>

export const ROUTE_ROLES: Record<string, UserRole[] | null> = {
  '/dashboard': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'],
  '/guide': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'],
  '/exceptions': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'],
  '/customers': ['SALES_STAFF', 'SALES_MANAGER', 'ADMIN'],
  '/contracts': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'DIRECTOR', 'ADMIN'],
  '/appendices': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'DIRECTOR', 'ADMIN'],
  '/pricing': ['SALES_STAFF', 'SALES_MANAGER', 'DIRECTOR', 'ADMIN'],
  '/quotes': ['CUSTOMER', 'SALES_STAFF', 'SALES_MANAGER', 'DIRECTOR', 'ADMIN'],
  '/operations': ['OPERATIONS', 'DIRECTOR', 'ADMIN'],
  '/shipments': ['OPERATIONS', 'DIRECTOR', 'ADMIN', 'CUSTOMER'],
  '/billing': ['ACCOUNTING', 'DIRECTOR', 'ADMIN'],
  '/esign': ['ACCOUNTING', 'DIRECTOR', 'ADMIN'],
  '/approvals': ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'DIRECTOR', 'ADMIN'],
  '/notifications': null,
  '/audit': ['DIRECTOR', 'ADMIN'],
  '/observability': ['DIRECTOR', 'ADMIN'],
  '/admin': ['ADMIN'],
  '/forbidden': null,
}

export type NavItem = {
  to: string
  labelKey: MessageKey
  icon: 'dashboard' | 'guide' | 'exceptions' | 'customers' | 'contracts' | 'appendices' | 'pricing' | 'operations' | 'shipments' | 'billing' | 'esign' | 'approvals' | 'notifications' | 'audit' | 'admin' | 'observability'
  roles: UserRole[] | null
}

export const NAV_SECTIONS: { labelKey: MessageKey; items: NavItem[] }[] = [
  {
    labelKey: 'section.overview',
    items: [
      { to: '/dashboard', labelKey: 'nav.dashboard', icon: 'dashboard', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'] },
      { to: '/guide', labelKey: 'nav.gettingStarted', icon: 'guide', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'] },
      { to: '/exceptions', labelKey: 'nav.exceptions', icon: 'exceptions', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'OPERATIONS', 'DIRECTOR', 'ADMIN'] },
    ],
  },
  {
    labelKey: 'section.commercial',
    items: [
      { to: '/customers', labelKey: 'nav.customers', icon: 'customers', roles: ['SALES_STAFF', 'SALES_MANAGER', 'ADMIN'] },
      { to: '/contracts', labelKey: 'nav.contracts', icon: 'contracts', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'DIRECTOR', 'ADMIN'] },
      { to: '/appendices', labelKey: 'nav.appendices', icon: 'appendices', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'DIRECTOR', 'ADMIN'] },
      { to: '/pricing', labelKey: 'nav.pricing', icon: 'pricing', roles: ['SALES_STAFF', 'SALES_MANAGER', 'DIRECTOR', 'ADMIN'] },
      { to: '/quotes', labelKey: 'nav.quotes', icon: 'contracts', roles: ['CUSTOMER', 'SALES_STAFF', 'SALES_MANAGER', 'DIRECTOR', 'ADMIN'] },
    ],
  },
  {
    labelKey: 'section.operations',
    items: [
      { to: '/operations', labelKey: 'nav.operations', icon: 'operations', roles: ['OPERATIONS', 'DIRECTOR', 'ADMIN'] },
      { to: '/shipments', labelKey: 'nav.shipments', icon: 'shipments', roles: ['OPERATIONS', 'DIRECTOR', 'ADMIN', 'CUSTOMER'] },
      { to: '/billing', labelKey: 'nav.billing', icon: 'billing', roles: ['ACCOUNTING', 'DIRECTOR', 'ADMIN'] },
    ],
  },
  {
    labelKey: 'section.governance',
    items: [
      { to: '/approvals', labelKey: 'nav.approvals', icon: 'approvals', roles: ['SALES_STAFF', 'SALES_MANAGER', 'LEGAL', 'ACCOUNTING', 'DIRECTOR', 'ADMIN'] },
      { to: '/esign', labelKey: 'nav.esign', icon: 'esign', roles: ['ACCOUNTING', 'DIRECTOR', 'ADMIN'] },
      { to: '/notifications', labelKey: 'nav.notifications', icon: 'notifications', roles: null },
      { to: '/audit', labelKey: 'nav.audit', icon: 'audit', roles: ['DIRECTOR', 'ADMIN'] },
      { to: '/observability', labelKey: 'nav.observability', icon: 'observability', roles: ['DIRECTOR', 'ADMIN'] },
      { to: '/admin', labelKey: 'nav.admin', icon: 'admin', roles: ['ADMIN'] },
    ],
  },
]

export function canAccessPath(pathname: string, hasRole: (...roles: UserRole[]) => boolean): boolean {
  const path = pathname.split('?')[0]
  const entries = Object.entries(ROUTE_ROLES).sort((a, b) => b[0].length - a[0].length)
  for (const [route, roles] of entries) {
    if (path === route || path.startsWith(`${route}/`)) {
      if (roles === null) return true
      return roles.some((role) => hasRole(role))
    }
  }
  return true
}

export function defaultHomePath(hasRole: (...roles: UserRole[]) => boolean): string {
  if (hasRole('CUSTOMER') && !hasRole('OPERATIONS', 'DIRECTOR', 'ADMIN')) return '/shipments'
  return '/dashboard'
}

export function roleDepartmentLabel(role: UserRole, t: (key: MessageKey) => string): string {
  const map: Partial<Record<UserRole, MessageKey>> = {
    SALES_STAFF: 'role.dept.sales',
    SALES_MANAGER: 'role.dept.sales',
    LEGAL: 'role.dept.legal',
    ACCOUNTING: 'role.dept.accounting',
    OPERATIONS: 'role.dept.operations',
    DIRECTOR: 'role.dept.director',
    ADMIN: 'role.dept.admin',
    CUSTOMER: 'role.dept.customer',
  }
  const key = map[role]
  return key ? t(key) : role.replace(/_/g, ' ')
}
