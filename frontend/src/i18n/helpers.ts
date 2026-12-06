import type { Locale, MessageKey } from '@/i18n/messages'

type TranslateFn = (key: MessageKey) => string

const STATUS_KEYS = new Set<string>([
  'ACTIVE', 'APPROVED', 'PUBLISHED', 'SIGNED', 'COMPLETED', 'DRAFT', 'IN_PROGRESS',
  'UNDER_REVIEW', 'PENDING', 'REVISION_REQUESTED', 'SUSPENDED', 'REJECTED', 'CANCELLED',
  'EXPIRED', 'NONE', 'LOCKED', 'OPEN', 'RECONCILED', 'ISSUED', 'SENT', 'FAILED',
  'PLANNED', 'IN_TRANSIT', 'DELIVERED', 'EXCEPTION', 'ON_TRACK', 'WATCH', 'LATE',
  'NEW', 'RESPONDED', 'CLOSED',
  'CALCULATED', 'SUBMITTED', 'PENDING_SEND', 'SIGNING', 'IN_REVIEW', 'EFFECTIVE',
])

export function tStatus(status: string, t: TranslateFn): string {
  const normalized = status.toUpperCase()
  if (STATUS_KEYS.has(normalized)) {
    return t(`status.${normalized}` as MessageKey)
  }
  return status.replace(/_/g, ' ')
}

export function formatDate(date: string | Date, locale: Locale): string {
  const value = typeof date === 'string' ? new Date(date) : date
  return value.toLocaleString('en-SG', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function formatNumber(value: number, locale: Locale): string {
  return value.toLocaleString('en-SG')
}

export function formatPeriod(period: string): string {
  const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(period)
  if (!match) return period
  const date = new Date(Number(match[1]), Number(match[2]) - 1, 1)
  return new Intl.DateTimeFormat('en-SG', { month: 'long', year: 'numeric' }).format(date)
}

export function formatShortDate(date: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date)
  if (!match) return date
  const value = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  return new Intl.DateTimeFormat('en-SG', { day: 'numeric', month: 'short', year: 'numeric' }).format(value)
}

export function documentPath(documentType: string, documentId: string): string | null {
  switch (documentType.toUpperCase()) {
    case 'CONTRACT':
      return `/contracts/${documentId}`
    case 'APPENDIX':
    case 'CONTRACT_APPENDIX':
      return `/appendices/${documentId}`
    case 'BILLING_SHEET':
    case 'BILLING':
      return `/billing/${documentId}`
    case 'PRICE_LIST':
    case 'PRICING':
      return `/pricing/${documentId}`
    default:
      return null
  }
}

export function entityPath(entityType: string, entityId: string): string | null {
  return documentPath(entityType, entityId)
}
