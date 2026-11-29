import { Link } from 'react-router-dom'
import { useLocale } from '@/context/LocaleContext'
import type { MessageKey } from '@/i18n/messages'
import type { UserRole } from '@/types/auth'

type StartAction = {
  to: string
  descriptionKey: MessageKey
  labelKey: MessageKey
}

const START_ACTIONS: Record<UserRole, StartAction> = {
  SALES_STAFF: { to: '/customers', descriptionKey: 'dash.orientation.sales', labelKey: 'dash.orientation.openCustomers' },
  SALES_MANAGER: { to: '/approvals', descriptionKey: 'dash.orientation.manager', labelKey: 'dash.orientation.openApprovals' },
  LEGAL: { to: '/approvals', descriptionKey: 'dash.orientation.legal', labelKey: 'dash.orientation.openApprovals' },
  OPERATIONS: { to: '/shipments', descriptionKey: 'dash.orientation.operations', labelKey: 'dash.orientation.openShipments' },
  ACCOUNTING: { to: '/billing', descriptionKey: 'dash.orientation.accounting', labelKey: 'dash.orientation.openBilling' },
  DIRECTOR: { to: '/exceptions', descriptionKey: 'dash.orientation.director', labelKey: 'dash.orientation.openExceptions' },
  ADMIN: { to: '/guide', descriptionKey: 'dash.orientation.admin', labelKey: 'dash.orientation.openGuide' },
  CUSTOMER: { to: '/shipments', descriptionKey: 'dash.orientation.customer', labelKey: 'dash.orientation.openShipments' },
}

const BUSINESS_STEPS = [
  ['dash.orientation.stepAgree', 'dash.orientation.stepAgreeDesc'],
  ['dash.orientation.stepApprove', 'dash.orientation.stepApproveDesc'],
  ['dash.orientation.stepRecord', 'dash.orientation.stepRecordDesc'],
  ['dash.orientation.stepBill', 'dash.orientation.stepBillDesc'],
] as const satisfies readonly (readonly [MessageKey, MessageKey])[]

export default function DashboardOrientation({ role }: { role: UserRole }) {
  const { t } = useLocale()
  const action = START_ACTIONS[role]

  return (
    <section className="dashboard-orientation" aria-labelledby="dashboard-orientation-title">
      <div className="dashboard-orientation-summary">
        <span className="dashboard-orientation-eyebrow">{t('dash.orientationEyebrow')}</span>
        <h2 id="dashboard-orientation-title">{t('dash.orientationTitle')}</h2>
        <p>{t('dash.orientationDescription')}</p>
        <Link to="/guide" className="dashboard-orientation-guide">
          {t('dash.orientationGuide')} <span aria-hidden="true">↗</span>
        </Link>
      </div>

      <ol className="dashboard-orientation-steps" aria-label={t('dash.orientationStepsLabel')}>
        {BUSINESS_STEPS.map(([titleKey, descriptionKey], index) => (
          <li key={titleKey}>
            <span className="dashboard-orientation-number" aria-hidden="true">0{index + 1}</span>
            <div>
              <strong>{t(titleKey)}</strong>
              <small>{t(descriptionKey)}</small>
            </div>
          </li>
        ))}
      </ol>

      <aside className="dashboard-orientation-next">
        <span>{t('dash.orientationNextLabel')}</span>
        <p>{t(action.descriptionKey)}</p>
        <Link to={action.to} className="dashboard-orientation-cta">
          {t(action.labelKey)} <span aria-hidden="true">→</span>
        </Link>
      </aside>
    </section>
  )
}
