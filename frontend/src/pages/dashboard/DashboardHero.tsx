import { Link } from 'react-router-dom'
import { roleDepartmentLabel } from '@/config/rbac'
import { useLocale } from '@/context/LocaleContext'
import { interpolate } from '@/i18n/messages'
import { moveHeroWithPointer, resetHeroPointer } from '@/lib/pointerParallax'
import type { UserRole } from '@/types/auth'
import './DashboardPage.css'

type Props = {
  role: UserRole
  name: string
  priorityCount: number
  approvalCount: number
  unreadCount: number
  showApprovals: boolean
}

export default function DashboardHero({
  role,
  name,
  priorityCount,
  approvalCount,
  unreadCount,
  showApprovals,
}: Props) {
  const { t } = useLocale()

  return (
    <section
      className="dashboard-hero dashboard-hero-v2"
      onPointerMove={moveHeroWithPointer}
      onPointerLeave={resetHeroPointer}
      aria-labelledby="dashboard-title"
    >
      <div className="dashboard-hero-scene" aria-hidden="true">
        <img src="/images/global-port-command-hero.png" alt="" />
      </div>
      <svg className="dashboard-route-art" viewBox="0 0 700 360" fill="none" aria-hidden="true">
        <path className="dashboard-route-grid" d="M0 72H700M0 144H700M0 216H700M0 288H700M105 0V360M210 0V360M315 0V360M420 0V360M525 0V360M630 0V360" />
        <path className="dashboard-route-line dashboard-route-line-a" d="M42 269C157 251 166 138 286 157C390 174 381 77 506 91C580 99 610 133 678 73" />
        <path className="dashboard-route-line dashboard-route-line-b" d="M112 44C185 87 200 236 334 252C456 267 486 205 670 239" />
        <circle className="dashboard-route-node" cx="286" cy="157" r="6" />
        <circle className="dashboard-route-node" cx="506" cy="91" r="6" />
        <circle className="dashboard-route-node dashboard-route-node-hub" cx="334" cy="252" r="8" />
      </svg>
      <div className="dashboard-hero-content">
        <div className="dashboard-hero-copy">
          <div className="dashboard-kicker">
            <span /> {t('dash.heroEyebrow')} <b>·</b> {roleDepartmentLabel(role, t).toUpperCase()}
          </div>
          <p className="dashboard-greeting">{interpolate(t('dash.heroGreeting'), { name: name.toUpperCase() })}</p>
          <h1 id="dashboard-title">{t('dash.heroTitleFirst')}<br /><em>{t('dash.heroTitleSecond')}</em></h1>
          <p>{t('dash.heroDescription')}</p>
          <div className="dashboard-hero-actions">
            <Link to="/exceptions" className="dashboard-primary-action">
              {t('dash.heroOpenPriority')} <span aria-hidden="true">↗</span>
            </Link>
            <Link to="/guide" className="dashboard-secondary-action">
              {t('dash.heroHowWorks')} <span aria-hidden="true">→</span>
            </Link>
          </div>
        </div>
        <aside className="dashboard-hero-console" aria-label={t('dash.heroConsoleAria')}>
          <div className="dashboard-console-heading">
            <div><span className="dashboard-console-signal" /> {t('dash.heroConsoleTitle')}</div>
            <span>{t('dash.heroAccessScope')}</span>
          </div>
          <Link to="/exceptions" className="dashboard-console-row">
            <span className="dashboard-console-index">01</span>
            <span><b>{t('dash.heroPriorityItems')}</b><small>{t('dash.heroAcrossWorkspace')}</small></span>
            <strong>{priorityCount}</strong>
          </Link>
          {showApprovals && (
            <Link to="/approvals" className="dashboard-console-row">
              <span className="dashboard-console-index">02</span>
              <span><b>{t('dash.heroMyApprovals')}</b><small>{t('dash.heroAssignedToRole')}</small></span>
              <strong>{approvalCount}</strong>
            </Link>
          )}
          <Link to="/notifications" className="dashboard-console-row">
            <span className="dashboard-console-index">03</span>
            <span><b>{t('dash.heroUnreadSignals')}</b><small>{t('dash.heroNotificationsToReview')}</small></span>
            <strong>{unreadCount}</strong>
          </Link>
          <div className="dashboard-console-footer">
            <span>{t('brand.name').toUpperCase()}</span><span>{t('dash.heroConsoleFooter')}</span>
          </div>
        </aside>
      </div>
      <div className="dashboard-hero-foot">
        <span>{t('dash.heroConnected')}</span>
        <span>{t('dash.heroConnectedAreas')}</span>
      </div>
    </section>
  )
}
