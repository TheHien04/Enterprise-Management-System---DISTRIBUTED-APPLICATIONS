import { canAccessPath, defaultHomePath } from '@/config/rbac'
import type { UserRole } from '@/types/auth'

const PENDING_PATH_KEY = 'udpt.postLoginPath'

export function rememberPostLoginPath(path: string) {
  if (!isSafePath(path)) return
  try {
    sessionStorage.setItem(PENDING_PATH_KEY, path)
  } catch {
    // Storage may be disabled; the login page can still use its role default.
  }
}

export function consumePostLoginPath(hasRole: (...roles: UserRole[]) => boolean): string {
  let path: string | null = null
  try {
    path = sessionStorage.getItem(PENDING_PATH_KEY)
    sessionStorage.removeItem(PENDING_PATH_KEY)
  } catch {
    return defaultHomePath(hasRole)
  }
  if (!path || !isSafePath(path)) return defaultHomePath(hasRole)
  const pathname = path.split(/[?#]/, 1)[0]
  return canAccessPath(pathname, hasRole) ? path : defaultHomePath(hasRole)
}

function isSafePath(path: string): boolean {
  if (
    path.length > 2048
    || !path.startsWith('/')
    || path.startsWith('//')
    || path.includes('://')
    || path.includes('\\')
  ) return false
  try {
    return new URL(path, window.location.origin).origin === window.location.origin
  } catch {
    return false
  }
}
