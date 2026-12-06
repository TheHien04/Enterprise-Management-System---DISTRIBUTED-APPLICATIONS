import { Link } from 'react-router-dom'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { canAccessPath, roleDepartmentLabel } from '@/config/rbac'
import { Icons } from '@/components/ui/icons'
import { FreightBrandMark } from '@/components/brand/FreightBrand'
import { PageHeader } from '@/components/ui'
import type { MessageKey } from '@/i18n/messages'
import type { UserRole } from '@/types/auth'
import type { ReactNode } from 'react'
import './GettingStartedPage.css'

type GuideLink = { to: string; labelKey: MessageKey }

const FIRST_STEP: Record<UserRole, { to: string; labelKey: MessageKey; summaryKey: MessageKey }> = {
  SALES_STAFF: { to: '/customers', labelKey: 'guide.openCustomers', summaryKey: 'guide.roleSales' },
  SALES_MANAGER: { to: '/approvals', labelKey: 'guide.openApprovals', summaryKey: 'guide.roleManager' },
  LEGAL: { to: '/approvals', labelKey: 'guide.openApprovals', summaryKey: 'guide.roleLegal' },
  OPERATIONS: { to: '/shipments', labelKey: 'guide.openShipments', summaryKey: 'guide.roleOperations' },
  ACCOUNTING: { to: '/billing', labelKey: 'guide.openBilling', summaryKey: 'guide.roleAccounting' },
  DIRECTOR: { to: '/exceptions', labelKey: 'guide.openExceptions', summaryKey: 'guide.roleDirector' },
  ADMIN: { to: '/observability', labelKey: 'guide.openObservatory', summaryKey: 'guide.roleAdmin' },
  CUSTOMER: { to: '/quotes', labelKey: 'guide.openQuotes', summaryKey: 'guide.roleCustomer' },
}

function makeStages(hasRole: (...roles: UserRole[]) => boolean, t: (key: MessageKey) => string) {
  const availableLinks = (...links: GuideLink[]) => links.filter(({ to }) => canAccessPath(to, hasRole))
  const stages: { title: string; description: string; icon: ReactNode; links: GuideLink[] }[] = [
    {
      title: t('guide.stage1'),
      description: t('guide.stage1Desc'),
      icon: Icons.customers,
      links: availableLinks(
        { to: '/quotes', labelKey: 'guide.openQuotes' },
        { to: '/customers', labelKey: 'guide.openCustomers' },
        { to: '/contracts', labelKey: 'guide.openContracts' },
      ),
    },
    {
      title: t('guide.stage2'),
      description: t('guide.stage2Desc'),
      icon: Icons.approvals,
      links: availableLinks({ to: '/approvals', labelKey: 'guide.openApprovals' }),
    },
    {
      title: t('guide.stage3'),
      description: t('guide.stage3Desc'),
      icon: Icons.operations,
      links: availableLinks(
        { to: '/pricing', labelKey: 'guide.openPricing' },
        { to: '/shipments', labelKey: 'guide.openShipments' },
        { to: '/operations', labelKey: 'guide.openOperations' },
      ),
    },
    {
      title: t('guide.stage4'),
      description: t('guide.stage4Desc'),
      icon: Icons.billing,
      links: availableLinks(
        { to: '/billing', labelKey: 'guide.openBilling' },
        { to: '/esign', labelKey: 'guide.openEsign' },
      ),
    },
    {
      title: t('guide.stage5'),
      description: t('guide.stage5Desc'),
      icon: Icons.observability,
      links: availableLinks(
        { to: '/exceptions', labelKey: 'guide.openExceptions' },
        { to: '/observability', labelKey: 'guide.openObservatory' },
      ),
    },
  ]

  return stages
}

const ARCHITECTURE = [
  { titleKey: 'guide.archClient', detailKey: 'guide.archClientDesc', icon: Icons.dashboard },
  { titleKey: 'guide.archGateway', detailKey: 'guide.archGatewayDesc', icon: Icons.observability },
  { titleKey: 'guide.archServices', detailKey: 'guide.archServicesDesc', icon: Icons.contracts },
  { titleKey: 'guide.archData', detailKey: 'guide.archDataDesc', icon: Icons.billing },
  { titleKey: 'guide.archEvents', detailKey: 'guide.archEventsDesc', icon: Icons.notifications },
] as const

const DISTRIBUTED_CONCEPTS = [
  { titleKey: 'guide.conceptLocalTxTitle', detailKey: 'guide.conceptLocalTxDesc' },
  { titleKey: 'guide.conceptDeliveryTitle', detailKey: 'guide.conceptDeliveryDesc' },
  { titleKey: 'guide.conceptConsistencyTitle', detailKey: 'guide.conceptConsistencyDesc' },
  { titleKey: 'guide.conceptFailureTitle', detailKey: 'guide.conceptFailureDesc' },
] as const

export default function GettingStartedPage() {
  const { user, hasRole } = useAuth()
  const { t } = useLocale()
  const role = user?.roles[0] ?? 'SALES_STAFF'
  const firstStep = FIRST_STEP[role]
  const stages = makeStages(hasRole, t)

  return (
    <div className="page-enter getting-started-page">
      <PageHeader
        eyebrow={t('guide.eyebrow')}
        title={t('guide.title')}
        subtitle={t('guide.subtitle')}
        actions={<Link to="/dashboard" className="btn btn-secondary btn-sm">{t('nav.dashboard')}</Link>}
      />

      <section className="guide-first-step" aria-labelledby="guide-first-step-title">
        <div className="guide-first-step-copy">
          <span className="guide-overline">{t('guide.laneLabel')} · {roleDepartmentLabel(role, t).toUpperCase()}</span>
          <p className="guide-first-step-label">{t('guide.rolePrompt')}</p>
          <h2 id="guide-first-step-title">{t(firstStep.summaryKey)}</h2>
          <Link to={firstStep.to} className="guide-cta">
            {t(firstStep.labelKey)} <span aria-hidden="true">↗</span>
          </Link>
        </div>
        <div className="guide-first-step-art" aria-hidden="true">
          <span className="guide-orbit guide-orbit-one" />
          <span className="guide-orbit guide-orbit-two" />
          <span className="guide-art-node guide-art-node-a" />
          <span className="guide-art-node guide-art-node-b" />
          <span className="guide-art-hub brand-mascot-frame"><FreightBrandMark /></span>
          <span className="guide-art-caption">AGREEMENT → SHIPMENT → BILL</span>
        </div>
      </section>

      <section className="guide-workflow" aria-labelledby="guide-workflow-title">
        <div className="guide-section-heading">
          <div>
            <span>{t('guide.workflowEyebrow')}</span>
            <h2 id="guide-workflow-title">{t('guide.workflowTitle')}</h2>
          </div>
          <p>{t('guide.workflowSubtitle')}</p>
        </div>
        <ol className="guide-stage-grid">
          {stages.map((stage, index) => (
            <li className="guide-stage" key={stage.title}>
              <div className="guide-stage-topline">
                <span className="guide-stage-number" aria-hidden="true">0{index + 1}</span>
                <span className="guide-stage-icon" aria-hidden="true">{stage.icon}</span>
              </div>
              <h3>{stage.title}</h3>
              <p>{stage.description}</p>
              {stage.links.length > 0 && (
                <div className="guide-stage-links">
                  {stage.links.map((link) => (
                    <Link to={link.to} key={link.to}>{t(link.labelKey)} <span aria-hidden="true">↗</span></Link>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section className="guide-data-example" aria-labelledby="guide-data-example-title">
        <div className="guide-data-heading">
          <div>
            <span>{t('guide.dataEyebrow')}</span>
            <h2 id="guide-data-example-title">{t('guide.dataTitle')}</h2>
          </div>
          <p>{t('guide.dataSummary')}</p>
        </div>
        <div className="guide-data-customer">
          <strong>{t('guide.dataCustomer')}</strong>
          <span>{t('guide.dataContract')}</span>
        </div>
        <ul className="guide-data-lines">
          {([
            ['guide.dataLineContainers20', 'guide.dataLineContainers20Amount'],
            ['guide.dataLineContainers40', 'guide.dataLineContainers40Amount'],
            ['guide.dataLineStorage', 'guide.dataLineStorageAmount'],
            ['guide.dataLineTransport', 'guide.dataLineTransportAmount'],
            ['guide.dataLineInspection', 'guide.dataLineInspectionAmount'],
          ] as const).map(([labelKey, amountKey]) => (
            <li key={labelKey}>
              <span>{t(labelKey)}</span>
              <strong>{t(amountKey)}</strong>
            </li>
          ))}
        </ul>
        <div className="guide-data-total">
          <span>{t('guide.dataTotalLabel')}</span>
          <strong>{t('guide.dataTotal')}</strong>
        </div>
        <p className="guide-data-note">{t('guide.dataNote')}</p>
      </section>

      <section className="guide-architecture" aria-labelledby="guide-architecture-title">
        <div className="guide-section-heading guide-dark-heading">
          <div>
            <span>{t('guide.architectureEyebrow')}</span>
            <h2 id="guide-architecture-title">{t('guide.architectureTitle')}</h2>
          </div>
          <p>{t('guide.architectureSubtitle')}</p>
        </div>
        <ol className="guide-architecture-flow">
          {ARCHITECTURE.map((node, index) => (
            <li className="guide-architecture-node" key={node.titleKey}>
              <span className="guide-architecture-icon" aria-hidden="true">{node.icon}</span>
              <strong>{t(node.titleKey)}</strong>
              <small>{t(node.detailKey)}</small>
              {index < ARCHITECTURE.length - 1 && <span className="guide-architecture-arrow" aria-hidden="true">→</span>}
            </li>
          ))}
        </ol>
        <div className="guide-concept-grid">
          {DISTRIBUTED_CONCEPTS.map((concept) => (
            <article className="guide-concept-card" key={concept.titleKey}>
              <h3>{t(concept.titleKey)}</h3>
              <p>{t(concept.detailKey)}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="guide-scope" aria-labelledby="guide-scope-title">
        <div className="guide-scope-heading">
          <span className="guide-scope-icon" aria-hidden="true">i</span>
          <div>
            <span>{t('guide.scopeEyebrow')}</span>
            <h2 id="guide-scope-title">{t('guide.scopeTitle')}</h2>
          </div>
        </div>
        <ul>
          <li>{t('guide.scopeReference')}</li>
          <li>{t('guide.scopeLicense')}</li>
          <li>{t('guide.scopeSynthetic')}</li>
          <li>{t('guide.scopeEsign')}</li>
          <li>{t('guide.scopeOps')}</li>
          <li>{t('guide.scopeProduction')}</li>
        </ul>
      </section>
    </div>
  )
}
