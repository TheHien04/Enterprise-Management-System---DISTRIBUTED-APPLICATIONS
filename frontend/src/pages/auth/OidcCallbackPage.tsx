import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useLocale } from '@/context/LocaleContext'
import { useAuth } from '@/context/AuthContext'
import type { UserRole } from '@/types/auth'
import { consumePostLoginPath } from '@/lib/postLoginRedirect'

export default function OidcCallbackPage() {
  const { completeOidcLogin } = useAuth()
  const { t } = useLocale()
  const navigate = useNavigate()
  const started = useRef(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (started.current) return
    started.current = true
    void completeOidcLogin()
      .then((user) => {
        const roleCheck = (...roles: UserRole[]) => roles.some((role) => user.roles.includes(role))
        navigate(consumePostLoginPath(roleCheck), { replace: true })
      })
      .catch(() => setError(t('login.oidcCallbackFailed')))
  }, [completeOidcLogin, navigate, t])

  return (
    <main className="login-panel" aria-live="polite">
      <div className="login-card">
        <h2>{error ? t('login.signInTitle') : t('common.signingIn')}</h2>
        {error && (
          <>
            <div className="alert alert-error" role="alert">{error}</div>
            <a className="btn btn-secondary" href="/login">{t('login.returnToSignIn')}</a>
          </>
        )}
      </div>
    </main>
  )
}
