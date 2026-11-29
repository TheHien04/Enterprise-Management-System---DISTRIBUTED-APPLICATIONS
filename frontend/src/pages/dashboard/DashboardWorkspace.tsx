import { Link } from 'react-router-dom'
import { Icons } from '@/components/ui/icons'
import { StatSkeletonGrid } from '@/components/ui'
import { interpolate, type MessageKey } from '@/i18n/messages'
import { daysUntil } from '@/lib/exceptions'
import type { ReactNode } from 'react'
import type { DashboardData } from './useDashboardData'

type ActionDefinition = {
  to: string
  titleKey: MessageKey
  detailKey: MessageKey
  metaKey: MessageKey
  tone: 'coral' | 'teal' | 'blue' | 'gold'
  icon: ReactNode
  visible: (data: DashboardData) => boolean
  value: (data: DashboardData) => string | number
  metaValues?: (data: DashboardData) => Record<string, string | number>
}

const ACTIONS: ActionDefinition[] = [
  {
    to: '/exceptions', titleKey: 'dash.card.priorityTitle', detailKey: 'dash.card.priorityDetail',
    metaKey: 'dash.card.priorityMeta', tone: 'coral', icon: Icons.exceptions,
    visible: () => true, value: (data) => data.exceptionCounts.total,
    metaValues: (data) => ({ critical: data.exceptionCounts.critical, warnings: data.exceptionCounts.warning }),
  },
  {
    to: '/approvals', titleKey: 'dash.card.approvalsTitle', detailKey: 'dash.card.approvalsDetail',
    metaKey: 'dash.card.approvalsMeta', tone: 'teal', icon: Icons.approvals,
    visible: (data) => data.canViewApprovals, value: (data) => data.inboxCount,
  },
  {
    to: '/contracts', titleKey: 'dash.card.contractsTitle', detailKey: 'dash.card.contractsDetail',
    metaKey: 'dash.card.contractsMeta', tone: 'blue', icon: Icons.contracts,
    visible: (data) => data.canViewContracts, value: (data) => data.contractsCount,
    metaValues: (data) => ({ active: data.activeContracts, review: data.pendingReview }),
  },
  {
    to: '/pricing', titleKey: 'dash.card.pricingTitle', detailKey: 'dash.card.pricingDetail',
    metaKey: 'dash.card.pricingMeta', tone: 'gold', icon: Icons.pricing,
    visible: (data) => data.canViewPricing, value: (data) => data.priceListCount,
  },
  {
    to: '/operations', titleKey: 'dash.card.operationsTitle', detailKey: 'dash.card.operationsDetail',
    metaKey: 'dash.card.operationsMeta', tone: 'teal', icon: Icons.operations,
    visible: (data) => data.canViewOperations, value: (data) => data.volumeCount,
    metaValues: (data) => ({ periods: data.openPeriods }),
  },
  {
    to: '/billing', titleKey: 'dash.card.billingTitle', detailKey: 'dash.card.billingDetail',
    metaKey: 'dash.card.billingMeta', tone: 'blue', icon: Icons.billing,
    visible: (data) => data.canViewBilling, value: (data) => data.billingCount,
  },
  {
    to: '/notifications', titleKey: 'dash.card.notificationsTitle', detailKey: 'dash.card.notificationsDetail',
    metaKey: 'dash.card.notificationsMeta', tone: 'gold', icon: Icons.notifications,
    visible: () => true, value: (data) => data.unreadCount,
  },
  {
    to: '/audit', titleKey: 'dash.card.auditTitle', detailKey: 'dash.card.auditDetail',
    metaKey: 'dash.card.auditMeta', tone: 'coral', icon: Icons.audit,
    visible: (data) => data.canViewAudit, value: () => 'AUDIT',
  },
]

function DashboardActions({ data }: { data: DashboardData }) {
  const cards = ACTIONS.filter((action) => action.visible(data))

  return (
    <>
      <div className="dashboard-section-heading">
        <div><span>{data.t('dash.workspaceIndex')}</span><h2>{data.t('dash.moveWorkForward')}</h2></div>
        <p>{data.t('dash.currentCountsScope')}</p>
      </div>
      <div className={`dashboard-action-grid dashboard-actions-${cards.length}`}>
        {cards.map((card, index) => (
          <Link
            to={card.to}
            key={card.to}
            className={`dashboard-action-card dashboard-action-${card.tone}${index === 0 ? ' dashboard-action-featured' : ''}`}
          >
            <span className="dashboard-action-icon">{card.icon}</span>
            <span className="dashboard-action-arrow" aria-hidden="true">↗</span>
            <span className="dashboard-action-eyebrow">
              {index === 0
                ? data.t('dash.startHere')
                : interpolate(data.t('dash.workspaceCardIndex'), { index: String(index + 1).padStart(2, '0') })}
            </span>
            <span className="dashboard-action-name">{data.t(card.titleKey)}</span>
            <span className="dashboard-action-value">{card.value(data)}</span>
            <span className="dashboard-action-detail">{data.t(card.detailKey)}</span>
            <span className="dashboard-action-meta">
              {interpolate(data.t(card.metaKey), card.metaValues?.(data) ?? {})}
            </span>
          </Link>
        ))}
      </div>
    </>
  )
}

function PriorityPanel({ data }: { data: DashboardData }) {
  return (
    <section className="dashboard-priority-panel" aria-labelledby="dashboard-priority-title">
      <div className="dashboard-panel-heading">
        <div>
          <span>{data.t('dash.priorityEyebrow')}</span>
          <h2 id="dashboard-priority-title">{data.t('dash.priorityTitle')}</h2>
        </div>
        <Link to="/exceptions">{data.t('dash.viewAll')} <span aria-hidden="true">↗</span></Link>
      </div>
      {data.exceptions.length === 0 && !data.hasPriorityDataErrors ? (
        <div className="dashboard-all-clear">
          <span aria-hidden="true">✓</span>
          <div><b>{data.t('dash.allClear')}</b><small>{data.t('dash.noExceptions')}</small></div>
        </div>
      ) : data.exceptions.length === 0 ? (
        <div className="dashboard-all-clear dashboard-data-incomplete">
          <span aria-hidden="true">!</span>
          <div><b>{data.t('dash.cannotConfirmClear')}</b><small>{data.t('dash.refreshBeforeTrusting')}</small></div>
        </div>
      ) : (
        <div className="dashboard-priority-list">
          {data.exceptions.slice(0, 4).map((item) => (
            <Link to={item.to} className={`dashboard-priority-row priority-${item.severity}`} key={item.id}>
              <span className="dashboard-priority-marker" aria-hidden="true" />
              <span className="dashboard-priority-copy">
                <small>{data.t(item.categoryKey)}</small>
                <b>{interpolate(data.t(item.titleKey), item.titleVars ?? {})}</b>
                {item.detailKey && <small>{interpolate(data.t(item.detailKey), item.detailVars ?? {})}</small>}
              </span>
              <span className="dashboard-priority-arrow" aria-hidden="true">↗</span>
            </Link>
          ))}
        </div>
      )}
    </section>
  )
}

function WorkflowPanel({ data }: { data: DashboardData }) {
  return (
    <section className="dashboard-workflow-panel" aria-labelledby="dashboard-flow-title">
      <div className="dashboard-panel-heading">
        <div><span>{data.t('dash.flowEyebrow')}</span><h2 id="dashboard-flow-title">{data.t('dash.flowTitle')}</h2></div>
      </div>
      <ol className="dashboard-workflow-steps">
        {data.flowSteps.map((step, index) => (
          <li key={step.title}>
            <span aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
            <div><b>{step.title}</b><small>{step.desc}</small></div>
          </li>
        ))}
      </ol>
    </section>
  )
}

function ExpiryWarnings({ data }: { data: DashboardData }) {
  const hasItems = data.expiringContracts.length > 0 || data.expiringPriceLists.length > 0

  return (
    <section className="card dashboard-expiry-card" aria-labelledby="dashboard-expiry-title">
      <div className="card-header">
        <div>
          <h2 className="card-title" id="dashboard-expiry-title">{data.t('dash.expiryWarnings')}</h2>
          <p className="card-subtitle">{data.t('dash.expiryWarningsSubtitle')}</p>
        </div>
      </div>
      {!hasItems ? (
        <p className="dashboard-expiry-empty">{data.t('dash.noExpiryWarnings')}</p>
      ) : (
        <div className="dashboard-expiry-content">
          {data.expiringContracts.length > 0 && (
            <div>
              <h3>{data.t('dash.expiringContracts')}</h3>
              <ul>
                {data.expiringContracts.map((contract) => (
                  <li key={contract.id}>
                    <Link to={`/contracts/${contract.id}`} className="link-primary"><span className="cell-mono">{contract.code}</span></Link>
                    <span>{interpolate(data.t('dash.expiresIn'), { days: daysUntil(contract.effective_to) })} · {contract.effective_to}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.expiringPriceLists.length > 0 && (
            <div>
              <h3>{data.t('dash.expiringPriceLists')}</h3>
              <ul>
                {data.expiringPriceLists.map((priceList) => (
                  <li key={priceList.id}>
                    <Link to={`/pricing/${priceList.id}`} className="link-primary">
                      <span className="cell-mono">{priceList.contract_code}</span> v{priceList.version}
                    </Link>
                    <span>{interpolate(data.t('dash.expiresIn'), { days: daysUntil(priceList.effective_to) })} · {priceList.effective_to}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

export default function DashboardWorkspace({ data }: { data: DashboardData }) {
  if (data.loading) return <StatSkeletonGrid count={4} />

  return (
    <div className="dashboard-workspace">
      {data.hasDataErrors && (
        <div className="dashboard-data-warning" role="status" aria-live="polite">
          <div>
            <strong>{data.t('dash.dataLoadWarningTitle')}</strong>
            <span>{data.t('dash.dataLoadWarningDescription')}</span>
          </div>
          <button type="button" className="dashboard-data-retry" onClick={() => void data.retryAll()}>
            {data.t('dash.retryData')}
          </button>
        </div>
      )}

      {data.inboxCount > 0 && (
        <div className="control-tower-cta">
          <div>
            <p className="control-tower-eyebrow">{data.t('dash.awaitingMe')}</p>
            <p className="control-tower-text">{interpolate(data.t('dash.awaitingMeDesc'), { count: data.inboxCount })}</p>
          </div>
          <Link to="/approvals" className="btn btn-sm">{data.t('dash.awaitingMeAction')}</Link>
        </div>
      )}

      <DashboardActions data={data} />
      <div className="dashboard-lower-grid">
        <PriorityPanel data={data} />
        <WorkflowPanel data={data} />
      </div>
      {data.canViewContracts && <ExpiryWarnings data={data} />}
    </div>
  )
}
