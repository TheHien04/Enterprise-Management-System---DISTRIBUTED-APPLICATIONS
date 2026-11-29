/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL: string
  readonly VITE_DEMO_MODE?: string
  readonly VITE_AUTH_MODE?: string
  readonly VITE_OIDC_AUTHORITY?: string
  readonly VITE_OIDC_CLIENT_ID?: string
  readonly VITE_OIDC_REDIRECT_URI?: string
  readonly VITE_OIDC_SCOPE?: string
  readonly DEV: boolean
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

interface Window {
  __UDPT_CONFIG__?: {
    authMode?: string
    oidcAuthority?: string
    oidcClientId?: string
    oidcRedirectUri?: string
    oidcScope?: string
  }
}
