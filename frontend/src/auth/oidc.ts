import {
  InMemoryWebStorage,
  UserManager,
  WebStorageStateStore,
} from 'oidc-client-ts'
import { isOidcConfigured, oidcSettings } from '@/config/runtimeConfig'

const userManager = isOidcConfigured
  ? new UserManager({
      authority: oidcSettings.authority,
      client_id: oidcSettings.clientId,
      redirect_uri: oidcSettings.redirectUri,
      post_logout_redirect_uri: `${window.location.origin}/login`,
      response_type: 'code',
      scope: oidcSettings.scope,
      automaticSilentRenew: false,
      monitorSession: false,
      stateStore: new WebStorageStateStore({
        store: window.sessionStorage,
        prefix: 'udpt.oidc.state.',
      }),
      // Do not persist bearer or refresh tokens in localStorage/sessionStorage.
      userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
    })
  : null

export async function startOidcLogin(): Promise<void> {
  if (!userManager) throw new Error('OIDC sign-in is not configured for this frontend')
  await userManager.signinRedirect()
}

export async function finishOidcLogin(): Promise<string> {
  if (!userManager) throw new Error('OIDC sign-in is not configured for this frontend')
  const user = await userManager.signinRedirectCallback()
  if (user.expired || !user.access_token) throw new Error('The identity provider returned an expired session')
  return user.access_token
}

export async function signOutFromOidc(): Promise<void> {
  if (!userManager) return
  await userManager.signoutRedirect()
}
