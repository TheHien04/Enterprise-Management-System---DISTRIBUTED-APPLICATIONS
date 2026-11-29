import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useLocale } from '@/context/LocaleContext'
import { tStatus } from '@/i18n/helpers'

const PAGE_CODES: Record<string, string> = {
  exceptions: '01',
  approvals: '02',
  customers: '03',
  contracts: '04',
  appendices: '04',
  pricing: '05',
  operations: '06',
  billing: '07',
  notifications: '08',
  audit: '09',
  esign: '10',
  admin: '11',
  observability: '12',
  guide: '13',
  shipments: '14',
}

type BadgeVariant = 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'primary'

const STATUS_MAP: Record<string, BadgeVariant> = {
  ACTIVE: 'success',
  APPROVED: 'success',
  PUBLISHED: 'success',
  SIGNED: 'success',
  COMPLETED: 'success',
  EFFECTIVE: 'success',
  ISSUED: 'success',
  OPEN: 'info',
  LOCKED: 'neutral',
  RECONCILED: 'success',
  DRAFT: 'neutral',
  IN_PROGRESS: 'info',
  UNDER_REVIEW: 'info',
  PENDING: 'warning',
  REVISION_REQUESTED: 'warning',
  SUSPENDED: 'warning',
  REJECTED: 'danger',
  CANCELLED: 'danger',
  EXPIRED: 'danger',
  IN_TRANSIT: 'info',
  DELIVERED: 'success',
  PLANNED: 'neutral',
  EXCEPTION: 'danger',
  ON_TRACK: 'success',
  WATCH: 'warning',
  LATE: 'danger',
}

function resolveVariant(status: string): BadgeVariant {
  return STATUS_MAP[status.toUpperCase()] ?? 'neutral'
}

export function StatusBadge({ status }: { status: string }) {
  const { t } = useLocale()
  const variant = resolveVariant(status)
  return <span className={`badge badge-${variant}`}>{tStatus(status, t)}</span>
}

export function PageHeader({
  eyebrow,
  title,
  subtitle,
  actions,
}: {
  eyebrow?: string
  title: string
  subtitle?: string
  actions?: ReactNode
}) {
  const { pathname } = useLocation()
  const pageKey = pathname.split('/').filter(Boolean)[0] ?? ''
  const pageCode = PAGE_CODES[pageKey] ?? '00'

  return (
    <div className="page-header page-header-command" data-page-code={pageCode}>
      <div className="page-header-copy">
        {eyebrow && <p className="page-eyebrow">{eyebrow}</p>}
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
      <div className="page-header-art" aria-hidden="true">
        <span className="page-header-index">{pageCode}</span>
        <svg viewBox="0 0 480 190" fill="none">
          <path className="page-header-route page-header-route-a" d="M12 142C83 142 89 55 167 55S244 133 314 133 375 42 468 42" />
          <path className="page-header-route page-header-route-b" d="M40 20C111 20 136 112 216 112S305 70 371 70 416 157 478 157" />
          <circle className="page-header-hub" cx="167" cy="55" r="5" />
          <circle className="page-header-hub" cx="314" cy="133" r="5" />
          <circle className="page-header-hub page-header-hub-gold" cx="371" cy="70" r="7" />
        </svg>
        <span className="page-header-art-caption">NETWORK / {pageCode}</span>
      </div>
    </div>
  )
}

export function PageCreateToggle({
  open,
  panelId,
  openLabel,
  closeLabel,
  onToggle,
}: {
  open: boolean
  panelId: string
  openLabel: string
  closeLabel: string
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      className={`btn page-create-toggle${open ? ' btn-secondary' : ''}`}
      aria-expanded={open}
      aria-controls={panelId}
      onClick={onToggle}
    >
      <span className="page-create-toggle-mark" aria-hidden="true">{open ? '−' : '+'}</span>
      {open ? closeLabel : openLabel}
    </button>
  )
}

export function StatCard({
  label,
  value,
  trend,
  icon,
}: {
  label: string
  value: string | number
  trend?: string
  icon?: ReactNode
}) {
  return (
    <div className="stat-card">
      {icon && <div className="stat-card-icon">{icon}</div>}
      <p className="stat-card-label">{label}</p>
      <p className="stat-card-value">{value}</p>
      {trend && <p className="stat-card-trend">{trend}</p>}
    </div>
  )
}

export function EmptyState({
  title,
  description,
  icon,
  action,
}: {
  title: string
  description?: string
  icon?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="empty-state">
      {icon && <div className="empty-state-icon">{icon}</div>}
      <p className="empty-state-title">{title}</p>
      {description && <p className="empty-state-text">{description}</p>}
      {action && <div className="empty-state-action">{action}</div>}
    </div>
  )
}

export function LoadingState({ label }: { label?: string }) {
  const { t } = useLocale()
  return (
    <div className="loading-state">
      <div className="spinner" />
      <span>{label ?? t('common.loading')}</span>
    </div>
  )
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="skeleton-table">
      <div className="skeleton skeleton-toolbar" />
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton skeleton-row" />
      ))}
    </div>
  )
}

export function StatSkeletonGrid({ count = 4 }: { count?: number }) {
  return (
    <div className="grid-stats">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton skeleton-stat" />
      ))}
    </div>
  )
}

export function DetailSkeleton() {
  return (
    <div className="detail-skeleton">
      <div className="skeleton skeleton-title" />
      <div className="skeleton skeleton-subtitle" />
      <div className="detail-skeleton-grid">
        <div className="skeleton skeleton-card" />
        <div className="skeleton skeleton-card" />
      </div>
    </div>
  )
}
