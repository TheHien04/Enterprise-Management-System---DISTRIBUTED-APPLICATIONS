import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useLocale } from '@/context/LocaleContext'
import { tStatus } from '@/i18n/helpers'
import { FreightBrandMark } from '@/components/brand/FreightBrand'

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
  quotes: '15',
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
  NEW: 'warning',
  RESPONDED: 'success',
  CLOSED: 'neutral',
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
          <path className="page-header-horizon" d="M8 151H472" />
          <g className="page-header-port" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
            <path d="M344 96V28h62v68M336 28h78M350 37h52M352 28l15-12h43M410 16v58M363 37v48M394 37v28" />
            <path d="M346 96h65M355 85h54M371 65l-8 20M394 65l9 20" />
          </g>
          <path className="page-header-waterline" d="M48 163c18-5 27 5 45 0s27 5 45 0 27 5 45 0 27 5 45 0" />
          <path className="page-header-waterline page-header-waterline-b" d="M196 171c16-4 23 4 39 0s23 4 39 0 23 4 39 0" />
          <path className="page-header-route page-header-route-a" d="M12 142C83 142 89 55 167 55S244 133 314 133 375 42 468 42" />
          <path className="page-header-route page-header-route-b" d="M40 20C111 20 136 112 216 112S305 70 371 70 416 157 478 157" />
          <circle className="page-header-hub" cx="167" cy="55" r="5" />
          <circle className="page-header-hub" cx="314" cy="133" r="5" />
          <g className="page-header-beacon" transform="translate(371 70)">
            <circle className="page-header-beacon-ring" r="12" />
            <circle className="page-header-hub page-header-hub-gold" r="5" />
          </g>
          <g className="page-header-cargo-ship">
            <g className="page-header-cargo-box page-header-cargo-box-one">
              <rect x="337" y="72" width="30" height="35" rx="3" fill="#e4a62c" />
              <path d="M344 78v23m7-23v23m7-23v23" stroke="#fff4d1" strokeOpacity=".55" strokeWidth="1.5" />
              <circle cx="344" cy="72" r="2" fill="#f4c45a" /><circle cx="360" cy="72" r="2" fill="#f4c45a" />
            </g>
            <g className="page-header-cargo-box page-header-cargo-box-two">
              <rect x="370" y="54" width="32" height="53" rx="3" fill="#20a0a5" />
              <path d="M377 61v38m7-38v38m7-38v38" stroke="#e6ffff" strokeOpacity=".42" strokeWidth="1.5" />
              <circle cx="378" cy="54" r="2" fill="#66c4c4" /><circle cx="394" cy="54" r="2" fill="#66c4c4" />
            </g>
            <g className="page-header-cargo-box page-header-cargo-box-three">
              <rect x="405" y="72" width="30" height="35" rx="3" fill="#66c4c4" />
              <path d="M412 78v23m7-23v23m7-23v23" stroke="#efffff" strokeOpacity=".62" strokeWidth="1.5" />
              <circle cx="412" cy="72" r="2" fill="#a8e8df" /><circle cx="428" cy="72" r="2" fill="#a8e8df" />
            </g>
            <path d="M326 109h128l-10 18c-3 5-8 8-14 8h-78c-10 0-19-6-23-15l-3-11z" fill="#102d43" stroke="#66c4c4" strokeWidth="2" />
            <circle cx="433" cy="117" r="2" fill="#f4c45a" /><circle cx="441" cy="117" r="2" fill="#f4c45a" />
            <path d="M433 125q4 4 8 0" stroke="#e6f7f3" strokeLinecap="round" strokeWidth="1.5" />
          </g>
        </svg>
        <span className="page-header-art-caption"><i aria-hidden="true" /> FREIGHT CONTROL / {pageCode}</span>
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
      <div className={`empty-state-visual${icon ? ' has-icon' : ''}`}>
        {icon && <div className="empty-state-icon">{icon}</div>}
        <span className="empty-state-mascot"><FreightBrandMark /></span>
      </div>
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
      <span className="loading-state-mascot"><FreightBrandMark /></span>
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
