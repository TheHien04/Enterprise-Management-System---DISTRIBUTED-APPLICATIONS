import { Link } from 'react-router-dom'
import { StatusBadge } from '@/components/ui'
import { useLocale } from '@/context/LocaleContext'
import { formatDate, formatNumber } from '@/i18n/helpers'
import { interpolate } from '@/i18n/messages'
import type { Shipment } from '@/types/domain'
import type { DashboardData } from './useDashboardData'
import './ShipmentPulse.css'

function isAtRisk(shipment: Shipment) {
  return shipment.status === 'EXCEPTION'
    || ['WATCH', 'LATE', 'EXCEPTION'].includes(shipment.risk_level)
}

function shipmentFreshness(shipments: Shipment[]) {
  return shipments
    .map((shipment) => shipment.last_event_at)
    .filter((value): value is string => typeof value === 'string' && !Number.isNaN(new Date(value).getTime()))
    .sort((left, right) => new Date(right).getTime() - new Date(left).getTime())[0]
}

const riskOrder: Record<string, number> = { EXCEPTION: 0, LATE: 1, WATCH: 2 }

export default function ShipmentPulse({ data }: { data: DashboardData }) {
  const { t, locale } = useLocale()
  if (!data.canViewOperations) return null

  const snapshot = data.shipmentSnapshot
  const shipments = snapshot.records
  const flagged = shipments
    .filter(isAtRisk)
    .sort((left, right) => {
      const riskDifference = (riskOrder[left.risk_level] ?? 3) - (riskOrder[right.risk_level] ?? 3)
      if (riskDifference !== 0) return riskDifference
      return new Date(right.last_event_at ?? right.created_at ?? 0).getTime()
        - new Date(left.last_event_at ?? left.created_at ?? 0).getTime()
    })
  const lastEvent = shipmentFreshness(shipments)
  const metrics = [
    { label: t('dash.shipmentSnapshotCount'), value: shipments.length, tone: 'navy', to: '/shipments' },
    { label: t('dash.shipmentInTransit'), value: shipments.filter((shipment) => shipment.status === 'IN_TRANSIT').length, tone: 'teal', to: '/shipments' },
    { label: t('dash.shipmentNeedsAttention'), value: flagged.length, tone: flagged.length ? 'gold' : 'teal', to: '/shipments?filter=AT_RISK' },
    { label: t('dash.shipmentDelivered'), value: shipments.filter((shipment) => shipment.status === 'DELIVERED').length, tone: 'blue', to: '/shipments' },
  ] as const

  return (
    <section className="shipment-pulse" aria-labelledby="shipment-pulse-title" aria-busy={snapshot.loading}>
      <div className="shipment-pulse-heading">
        <div>
          <span className="shipment-pulse-eyebrow">{t('dash.shipmentPulseEyebrow')}</span>
          <h2 id="shipment-pulse-title">{t('dash.shipmentPulseTitle')}</h2>
          <p>{t('dash.shipmentPulseDescription')}</p>
        </div>
        <Link to="/shipments" className="shipment-pulse-open">{t('dash.shipmentPulseOpen')} <span aria-hidden="true">↗</span></Link>
      </div>

      {snapshot.loading ? (
        <div className="shipment-pulse-loading" role="status">{t('dash.shipmentPulseLoading')}</div>
      ) : snapshot.error ? (
        <div className="shipment-pulse-error" role="status">
          <span>{t('dash.shipmentPulseUnavailable')}</span>
          <button type="button" onClick={() => { void snapshot.reload().catch(() => undefined) }}>{t('dash.retryData')}</button>
        </div>
      ) : (
        <>
          <div className="shipment-pulse-metrics" aria-label={t('dash.shipmentPulseMetrics')}>
            {metrics.map((metric) => (
              <Link key={metric.label} to={metric.to} className={`shipment-pulse-metric shipment-pulse-${metric.tone}`}>
                <span>{metric.label}</span>
                <strong>{formatNumber(metric.value, locale)}</strong>
              </Link>
            ))}
          </div>
          <div className="shipment-pulse-detail">
            <div className="shipment-pulse-exceptions">
              <div className="shipment-pulse-subheading">
                <h3>{t('dash.shipmentAttentionQueue')}</h3>
                <Link to="/shipments?filter=AT_RISK">{t('dash.viewAll')} <span aria-hidden="true">→</span></Link>
              </div>
              {flagged.length === 0 ? (
                <p className="shipment-pulse-empty">{t('dash.shipmentNoExceptions')}</p>
              ) : (
                <ol>
                  {flagged.slice(0, 3).map((shipment) => (
                    <li key={shipment.id}>
                      <Link to={`/shipments?filter=AT_RISK&q=${encodeURIComponent(shipment.shipment_reference)}`}>
                        <span className="shipment-pulse-reference">{shipment.shipment_reference}</span>
                        <span className="shipment-pulse-route">{shipment.origin_location_code} <i aria-hidden="true">→</i> {shipment.destination_location_code}</span>
                        <StatusBadge status={shipment.risk_level} />
                      </Link>
                    </li>
                  ))}
                </ol>
              )}
            </div>
            <aside className="shipment-pulse-provenance">
              <span className="shipment-pulse-signal" aria-hidden="true" />
              <div>
                <strong>{t('dash.shipmentSnapshotSource')}</strong>
                <p>{interpolate(t('dash.shipmentSnapshotScope'), { count: formatNumber(shipments.length, locale) })}</p>
                <p>{t('dash.shipmentSnapshotDataNote')}</p>
                <small>{lastEvent ? interpolate(t('dash.shipmentLastRecordedEvent'), { date: formatDate(lastEvent, locale) }) : t('dash.shipmentNoRecordedEvents')}</small>
              </div>
            </aside>
          </div>
        </>
      )}
    </section>
  )
}
