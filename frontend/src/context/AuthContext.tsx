import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { AuthUser, UserRole } from '@/types/auth'
import { getCurrentSession, login as loginRequest } from '@/api/auth'
import { clearAccessToken, setAccessToken } from '@/auth/tokenStore'
import { finishOidcLogin, signOutFromOidc, startOidcLogin } from '@/auth/oidc'
import { authMode } from '@/config/runtimeConfig'

interface AuthContextValue {
  user: AuthUser | null
  isAuthenticated: boolean
  login: (username: string, password: string) => Promise<AuthUser>
  loginWithOidc: () => Promise<void>
  completeOidcLogin: () => Promise<AuthUser>
  logout: () => Promise<void>
  hasRole: (...roles: UserRole[]) => boolean
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)

  useEffect(() => {
    // Remove bearer tokens/profile objects persisted by older builds.
    localStorage.removeItem('access_token')
    localStorage.removeItem('udpt_auth_user')
    const expireSession = () => {
      clearAccessToken()
      setUser(null)
    }
    window.addEventListener('udpt:auth-expired', expireSession)
    return () => window.removeEventListener('udpt:auth-expired', expireSession)
  }, [])

  const value = useMemo<AuthContextValue>(() => {
    const establishSession = async (token: string) => {
      setAccessToken(token)
      try {
        const session = await getCurrentSession()
        const nextUser: AuthUser = {
          username: session.username,
          subject: session.subject,
          roles: session.roles,
          fullName: session.full_name,
        }
        setUser(nextUser)
        return nextUser
      } catch (error) {
        clearAccessToken()
        throw error
      }
    }

    return {
      user,
      isAuthenticated: Boolean(user),
      login: async (username, password) => {
        const response = await loginRequest(username, password)
        return establishSession(response.access_token)
      },
      loginWithOidc: async () => startOidcLogin(),
      completeOidcLogin: async () => establishSession(await finishOidcLogin()),
      logout: async () => {
        clearAccessToken()
        setUser(null)
        if (authMode === 'oidc') {
          try {
            await signOutFromOidc()
          } catch {
            window.location.assign('/login')
          }
        }
      },
      hasRole: (...roles) => Boolean(user && roles.some((role) => user.roles.includes(role))),
    }
  }, [user])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
