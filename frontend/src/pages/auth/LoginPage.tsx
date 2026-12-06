import { FormEvent, useEffect, useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { defaultHomePath } from '@/config/rbac'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { FreightBrandMark } from '@/components/brand/FreightBrand'
import type { UserRole } from '@/types/auth'
import { isDemoMode, isOidcConfigured } from '@/config/runtimeConfig'
import { moveHeroWithPointer, resetHeroPointer } from '@/lib/pointerParallax'
import { consumePostLoginPath, rememberPostLoginPath } from '@/lib/postLoginRedirect'

const DEMO_ACCOUNTS: { username: string; role: UserRole; labelKey: 'login.demoSales' | 'login.demoManager' | 'login.demoLegal' | 'login.demoAccounting' | 'login.demoOperations' | 'login.demoCustomer' | 'login.demoDirector' | 'login.demoAdmin' }[] = [
  { username: 'sale01', role: 'SALES_STAFF', labelKey: 'login.demoSales' },
  { username: 'sale02', role: 'SALES_STAFF', labelKey: 'login.demoSales' },
  { username: 'manager01', role: 'SALES_MANAGER', labelKey: 'login.demoManager' },
  { username: 'legal01', role: 'LEGAL', labelKey: 'login.demoLegal' },
  { username: 'ops01', role: 'OPERATIONS', labelKey: 'login.demoOperations' },
  { username: 'customer01', role: 'CUSTOMER', labelKey: 'login.demoCustomer' },
  { username: 'account01', role: 'ACCOUNTING', labelKey: 'login.demoAccounting' },
  { username: 'director01', role: 'DIRECTOR', labelKey: 'login.demoDirector' },
  { username: 'admin01', role: 'ADMIN', labelKey: 'login.demoAdmin' },
]

export default function LoginPage() {
  const { login, loginWithOidc, isAuthenticated, hasRole } = useAuth()
  const { t } = useLocale()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [username, setUsername] = useState(isDemoMode ? 'sale01' : '')
  const [password, setPassword] = useState(isDemoMode ? 'sale01' : '')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    const returnTo = searchParams.get('returnTo')
    if (returnTo) rememberPostLoginPath(returnTo)
  }, [searchParams])

  if (isAuthenticated) {
    return <Navigate to={defaultHomePath(hasRole)} replace />
  }

  async function signInAs(demoUser: string) {
    setUsername(demoUser)
    setPassword(demoUser)
    setLoading(true)
    setError('')
    try {
      await login(demoUser, demoUser)
      const account = DEMO_ACCOUNTS.find((item) => item.username === demoUser)
      const roleCheck = (...roles: UserRole[]) => Boolean(account && roles.includes(account.role))
      navigate(consumePostLoginPath(roleCheck), { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : t('login.failed'))
    } finally {
      setLoading(false)
    }
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const loggedIn = await login(username, password)
      const roleCheck = (...roles: UserRole[]) => roles.some((r) => loggedIn.roles.includes(r))
      navigate(consumePostLoginPath(roleCheck), { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : t('login.failed'))
    } finally {
      setLoading(false)
    }
  }

  async function handleOidcSignIn() {
    setLoading(true)
    setError('')
    try {
      await loginWithOidc()
    } catch (err) {
      setError(err instanceof Error ? err.message : t('login.failed'))
      setLoading(false)
    }
  }

  return (
    <div className="login-shell">
      <section
        className="login-hero"
        onPointerMove={moveHeroWithPointer}
        onPointerLeave={resetHeroPointer}
      >
        <div className="login-hero-photo" aria-hidden="true">
          <img src="/images/logistics-port-hero.jpg" alt="" />
        </div>
        <div className="login-brand">
          <div className="login-brand-mark">
            <div className="login-brand-icon brand-mascot-frame"><FreightBrandMark /></div>
            <div>
              <span className="login-brand-name">{t('brand.name')}</span>
              <span className="login-brand-tag">{t('login.brandTag')}</span>
            </div>
          </div>
        </div>

        <div className="login-network-visual" aria-hidden="true">
          <svg viewBox="0 0 640 440" fill="none" focusable="false">
            <path className="route-secondary" d="M70 285C145 256 151 163 247 177C330 189 352 306 445 282C506 266 520 190 588 158" />
            <path className="route-main" d="M58 335C145 321 177 263 247 177C315 94 375 104 435 173C484 230 524 221 600 115" />
            <path className="route-secondary" d="M247 177C272 265 328 324 402 345C471 364 522 327 588 288" />
            <circle className="route-node" cx="70" cy="285" r="4" />
            <circle className="route-hub" cx="247" cy="177" r="5" />
            <circle className="route-node" cx="435" cy="173" r="4" />
            <circle className="route-hub" cx="588" cy="158" r="5" />
            <circle className="route-node" cx="402" cy="345" r="4" />
            <circle className="route-node" cx="600" cy="115" r="4" />
          </svg>
        </div>

        <div className="login-hero-content">
          <h1>{t('login.heroTitle')}</h1>
          <p>{t('login.heroSubtitle')}</p>
        </div>

        <div className="login-hero-stats">
          <div>
            <span className="login-stat-value">8</span>
            <span className="login-stat-label">{t('login.statMicroservices')}</span>
          </div>
          <div>
            <span className="login-stat-value">5-step</span>
            <span className="login-stat-label">{t('login.statWorkflow')}</span>
          </div>
          <div>
            <span className="login-stat-value">RBAC</span>
            <span className="login-stat-label">{t('login.statRbac')}</span>
          </div>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="login-card-header">
            <h2>{t('login.signInTitle')}</h2>
            <p>{t('login.signInSubtitle')}</p>
          </div>

          {isDemoMode ? <form className="login-form" onSubmit={handleSubmit}>
            <div className="form-field">
              <label htmlFor="username">{t('form.username')}</label>
              <input
                id="username"
                className="input"
                placeholder={t('login.usernamePlaceholder')}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
              />
            </div>
            <div className="form-field">
              <label htmlFor="password">{t('form.password')}</label>
              <input
                id="password"
                className="input"
                type="password"
                placeholder={t('login.passwordPlaceholder')}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            </div>
            {error && <div className="alert alert-error" role="alert">{error}</div>}
            <button className="btn" type="submit" disabled={loading} style={{ width: '100%' }}>
              {loading ? t('common.signingIn') : t('login.submitButton')}
            </button>
          </form> : isOidcConfigured ? <div className="login-form">
            {error && <div className="alert alert-error" role="alert">{error}</div>}
            <button className="btn" type="button" disabled={loading} onClick={handleOidcSignIn} style={{ width: '100%' }}>
              {loading ? t('common.signingIn') : t('login.oidcButton')}
            </button>
          </div> : <div className="alert alert-error" role="alert">{t('login.ssoNotConfigured')}</div>}

          {isDemoMode && <div className="login-hint">
            <strong>{t('login.demoHint')}</strong>
            <p style={{ margin: '8px 0 4px', fontSize: 13 }}>{t('login.demoPasswordHint')}</p>
            <div className="login-demo-grid">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.username}
                  type="button"
                  className="login-demo-chip"
                  disabled={loading}
                  onClick={() => signInAs(account.username)}
                >
                  <span className="login-demo-chip-user">{account.username}</span>
                  <span className="login-demo-chip-role">{t(account.labelKey)}</span>
                </button>
              ))}
            </div>
          </div>}
        </div>
      </section>
    </div>
  )
}
