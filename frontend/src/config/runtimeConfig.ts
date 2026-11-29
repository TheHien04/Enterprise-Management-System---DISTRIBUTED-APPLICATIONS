const runtime = typeof window === 'undefined' ? undefined : window.__UDPT_CONFIG__

export const authMode = runtime?.authMode
  ?? import.meta.env.VITE_AUTH_MODE
  ?? (import.meta.env.DEV || import.meta.env.VITE_DEMO_MODE === 'true' ? 'demo' : 'oidc')
export const isDemoMode = authMode === 'demo'
export const oidcSettings = {
  authority: runtime?.oidcAuthority ?? import.meta.env.VITE_OIDC_AUTHORITY ?? '',
  clientId: runtime?.oidcClientId ?? import.meta.env.VITE_OIDC_CLIENT_ID ?? '',
  redirectUri:
    runtime?.oidcRedirectUri
    ?? import.meta.env.VITE_OIDC_REDIRECT_URI
    ?? (typeof window === 'undefined' ? '' : `${window.location.origin}/auth/callback`),
  scope: runtime?.oidcScope ?? import.meta.env.VITE_OIDC_SCOPE ?? 'openid profile email',
}

export const isOidcConfigured =
  authMode === 'oidc'
  && Boolean(oidcSettings.authority && oidcSettings.clientId && oidcSettings.redirectUri)
