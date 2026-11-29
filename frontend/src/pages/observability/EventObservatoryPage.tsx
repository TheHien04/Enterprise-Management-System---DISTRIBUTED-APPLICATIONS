import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { auditApi, observabilityApi, workflowsApi } from '@/api/modules'
import { ApiError } from '@/api/client'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { Icons } from '@/components/ui/icons'
import { LoadingState, PageHeader, StatCard } from '@/components/ui'
import type { AuditLog, ObservabilityOverview, SystemComponent, WorkflowStatusDelivery } from '@/types/domain'
import './EventObservatoryPage.css'

const ENTITY_TYPES = [
  'CONTRACT',
  'APPENDIX',
  'PRICE_LIST',
  'BILLING_SHEET',
  'SIGNING_SESSION',
  'VOLUME',
  'BILLING_PERIOD',
  'WORKFLOW',
  'CUSTOMER',
]

function statusLabel(status: SystemComponent['status']) {
  if (status === 'ok') return 'Reachable'
  if (status === 'degraded') return 'Degraded'
  return 'Unavailable'
}

function formatLatency(value: number | null) {
  return value === null ? 'No response' : `${value} ms`
}

function formatDate(value: string) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-SG', { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function StatePill({ status }: { status: SystemComponent['status'] }) {
  return (
    <span className={`obs-state obs-state-${status}`}>
      <i aria-hidden="true" />{statusLabel(status)}
    </span>
  )
}

function ServiceNode({
  component,
  selected,
  onSelect,
}: {
  component: SystemComponent
  selected: boolean
  onSelect: (componentId: string) => void
}) {
  return (
    <button
      type="button"
      className={`obs-service-node obs-node-${component.status}${selected ? ' selected' : ''}`}
      onClick={() => onSelect(component.id)}
      aria-pressed={selected}
    >
      <span className="obs-node-topline"><i aria-hidden="true" />{statusLabel(component.status)}</span>
      <strong>{component.name}</strong>
      <span className="obs-node-latency">{formatLatency(component.latency_ms)}</span>
    </button>
  )
}

function AuditEvent({ event }: { event: AuditLog }) {
  const stateText = (value: AuditLog['before_state']) => {
    if (!value) return null
    if (typeof value === 'string') {
      try {
        return JSON.stringify(JSON.parse(value) as unknown, null, 2)
      } catch {
        return value
      }
    }
    return JSON.stringify(value, null, 2)
  }
  const before = stateText(event.before_state)
  const after = stateText(event.after_state)

  return (
    <li className="obs-audit-event">
      <span className="obs-audit-marker" aria-hidden="true" />
      <div className="obs-audit-content">
        <div className="obs-audit-event-head">
          <strong>{event.action.replace(/_/g, ' ')}</strong>
          <time dateTime={event.created_at}>{formatDate(event.created_at)}</time>
        </div>
        <div className="obs-audit-meta"><span>{event.actor_id}</span><span>{event.entity_type}</span></div>
        {event.note && <p>{event.note}</p>}
        {(before || after) && (
          <details className="obs-audit-state">
            <summary>Inspect recorded state</summary>
            <div className="obs-state-diff">
              {before && <pre><b>Before</b>{before}</pre>}
              {after && <pre><b>After</b>{after}</pre>}
            </div>
          </details>
        )}
      </div>
    </li>
  )
}

export default function EventObservatoryPage() {
  const { t } = useLocale()
  const { hasRole } = useAuth()
  const canReviewCallbacks = hasRole('DIRECTOR', 'ADMIN')
  const canReplayCallbacks = hasRole('ADMIN')
  const [overview, setOverview] = useState<ObservabilityOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [overviewError, setOverviewError] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState('api-gateway')
  const [entityType, setEntityType] = useState('CONTRACT')
  const [entityId, setEntityId] = useState('')
  const [traceLoading, setTraceLoading] = useState(false)
  const [traceError, setTraceError] = useState<string | null>(null)
  const [traceEvents, setTraceEvents] = useState<AuditLog[] | null>(null)
  const [callbackDeadLetters, setCallbackDeadLetters] = useState<WorkflowStatusDelivery[]>([])
  const [callbackLoading, setCallbackLoading] = useState(false)
  const [callbackError, setCallbackError] = useState<string | null>(null)
  const [callbackNotice, setCallbackNotice] = useState<string | null>(null)
  const [replayingDeliveryId, setReplayingDeliveryId] = useState<string | null>(null)

  const refreshOverview = useCallback(async () => {
    setRefreshing(true)
    try {
      const response = await observabilityApi.overview()
      setOverview(response.data)
      setOverviewError(null)
    } catch (error) {
      setOverviewError(error instanceof Error ? error.message : 'Could not query service health.')
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  const refreshCallbackDeadLetters = useCallback(async () => {
    setCallbackLoading(true)
    try {
      const response = await workflowsApi.listStatusDeliveries('DEAD_LETTER')
      setCallbackDeadLetters(response.data)
      setCallbackError(null)
    } catch (error) {
      setCallbackError(error instanceof Error ? error.message : 'Could not load callback dead letters.')
    } finally {
      setCallbackLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshOverview()
    if (!autoRefresh) return
    const interval = window.setInterval(() => void refreshOverview(), 60_000)
    return () => window.clearInterval(interval)
  }, [autoRefresh, refreshOverview])

  useEffect(() => {
    if (canReviewCallbacks) void refreshCallbackDeadLetters()
  }, [canReviewCallbacks, refreshCallbackDeadLetters])

  const components = overview?.components ?? []
  const componentById = useMemo(
    () => new Map(components.map((component) => [component.id, component])),
    [components],
  )
  const domains = components.filter((component) => component.group === 'domain')
  const consumers = components.filter((component) => component.group === 'consumer')
  const selectedComponent = componentById.get(selectedId) ?? components[0] ?? null
  const outboxSources = components.filter((component) => component.outbox !== null)
  const summary = overview?.summary
  const outboxCoverageComplete = !!summary && summary.outbox_sources_reporting === summary.outbox_sources_total

  async function traceEntity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const cleanId = entityId.trim()
    if (!cleanId) return
    setTraceLoading(true)
    setTraceError(null)
    try {
      const response = await auditApi.list(entityType, cleanId)
      setTraceEvents(response.data)
    } catch (error) {
      setTraceError(error instanceof ApiError ? error.message : 'Could not load the audit trace.')
      setTraceEvents(null)
    } finally {
      setTraceLoading(false)
    }
  }

  async function replayCallback(delivery: WorkflowStatusDelivery) {
    setReplayingDeliveryId(delivery.id)
    setCallbackNotice(null)
    setCallbackError(null)
    try {
      await workflowsApi.replayStatusDelivery(delivery.id)
      setCallbackNotice(`Callback replay queued for ${delivery.document_type} ${delivery.document_id}.`)
      await refreshCallbackDeadLetters()
    } catch (error) {
      setCallbackError(error instanceof ApiError ? error.message : 'Could not queue callback replay.')
    } finally {
      setReplayingDeliveryId(null)
    }
  }

  const sampleTime = overview?.sampled_at ? formatDate(overview.sampled_at) : '—'
  const lastSampleShort = overview?.sampled_at
    ? new Intl.DateTimeFormat('en-SG', { hour: '2-digit', minute: '2-digit' }).format(new Date(overview.sampled_at))
    : '—'

  return (
    <div className="page-enter page-observability">
      <PageHeader
        eyebrow="DISTRIBUTED SYSTEMS / OBSERVABILITY"
        title={t('page.observability.title')}
        subtitle={t('page.observability.subtitle')}
        actions={(
          <button type="button" className="btn" onClick={() => void refreshOverview()} disabled={refreshing}>
            <span aria-hidden="true">↻</span>{refreshing ? 'Refreshing' : 'Refresh probes'}
          </button>
        )}
      />

      <div className="obs-toolbar">
        <div className="obs-sample-status">
          <span className={`obs-overall-mark obs-overall-${overview?.overall_status ?? 'unavailable'}`} />
          <div><b>{overview ? statusLabel(overview.overall_status) : loading ? 'Sampling system' : 'Probe unavailable'}</b><small>{overview ? `Last sample · ${sampleTime}` : 'Waiting for first response'}</small></div>
        </div>
        <label className="obs-auto-refresh"><input type="checkbox" checked={autoRefresh} onChange={(event) => setAutoRefresh(event.target.checked)} /><span>Auto refresh every 60 seconds</span></label>
      </div>

      {overviewError && (
        <div className={`alert ${overview ? 'alert-warning' : 'alert-danger'}`} role="status">
          {overview ? `Refresh failed; showing the last successful sample. ${overviewError}` : overviewError}
          {!overview && <button className="btn btn-sm" onClick={() => void refreshOverview()}>Try again</button>}
        </div>
      )}

      {loading && !overview ? (
        <LoadingState label="Probing gateway, services, Redis, Kafka, and outboxes…" />
      ) : overview ? (
        <>
          <div className="grid-stats obs-summary-grid">
            <StatCard
              label="Responsive components"
              value={`${summary?.healthy_components ?? 0} / ${summary?.total_components ?? 0}`}
              trend="Service health, Redis PING, Kafka metadata, and outbox probes"
              icon={Icons.observability}
            />
            <StatCard
              label="Pending outbox events"
              value={outboxCoverageComplete ? summary?.pending_outbox_events ?? 0 : 'Partial'}
              trend={`${summary?.outbox_sources_reporting ?? 0} of ${summary?.outbox_sources_total ?? 0} outbox probes reporting`}
              icon={Icons.inbox}
            />
            <StatCard
              label="Dead-letter events"
              value={outboxCoverageComplete ? summary?.dead_letter_events ?? 0 : 'Partial'}
              trend={outboxCoverageComplete ? 'Across reporting transactional outboxes' : 'One or more outbox counts are unknown'}
              icon={Icons.exceptions}
            />
            <StatCard
              label="Kafka consumer lag"
              value={summary?.consumer_lag ?? '—'}
              trend={`${summary?.consumer_lag_sources_reporting ?? 0} of ${summary?.consumer_lag_sources_total ?? 0} consumer groups reporting`}
              icon={Icons.notifications}
            />
            <StatCard
              label="Consumer DLQ since process start"
              value={summary?.consumer_dead_letter_events ?? '—'}
              trend="In-memory counter across reporting consumer processes"
              icon={Icons.exceptions}
            />
            <StatCard
              label="Kafka DLQ records retained"
              value={summary?.consumer_dlq_retained_records ?? '—'}
              trend="Durable records in the broker topic; replay preserves history"
              icon={Icons.exceptions}
            />
            <StatCard
              label="Last sample"
              value={lastSampleShort}
              trend="Clock time from this browser session"
              icon={Icons.audit}
            />
          </div>

          <section className="card obs-topology-card" aria-labelledby="obs-topology-title">
            <div className="card-header obs-section-header">
              <div><p className="obs-section-kicker">EVENT BACKBONE / 01</p><h2 className="card-title" id="obs-topology-title">Distributed service topology</h2><p className="card-subtitle">Select a node to inspect its latest probe and queue details.</p></div>
              <span className="obs-delivery-note"><i aria-hidden="true" />Bounded retries · duplicate-safe consumers</span>
            </div>

            <div className="obs-topology" aria-label="Event delivery path from gateway through domain services, transactional outboxes, Kafka, and consumers">
              <div className="obs-flow-stage obs-edge-stage">
                <span className="obs-stage-label">01 / REQUEST EDGE</span>
                {componentById.has('api-gateway') && <ServiceNode component={componentById.get('api-gateway')!} selected={selectedId === 'api-gateway'} onSelect={setSelectedId} />}
              </div>
              <div className="obs-flow-connector" aria-hidden="true"><span>HTTP</span><i /></div>
              <div className="obs-flow-stage obs-domain-stage">
                <span className="obs-stage-label">02 / DOMAIN SERVICES</span>
                <div className="obs-domain-grid">
                  {domains.map((component) => <ServiceNode key={component.id} component={component} selected={selectedId === component.id} onSelect={setSelectedId} />)}
                </div>
              </div>
              <div className="obs-flow-connector obs-event-connector" aria-hidden="true"><span>OUTBOX</span><i /></div>
              <div className="obs-flow-stage obs-outbox-stage">
                <span className="obs-stage-label">03 / DURABLE QUEUE</span>
                <button type="button" className="obs-queue-node" onClick={() => setSelectedId('workflow-service')}>
                  <span className="obs-queue-glyph" aria-hidden="true">⇄</span>
                  <strong>Transactional outboxes</strong>
                  <small>{summary?.outbox_sources_reporting ?? 0} / {summary?.outbox_sources_total ?? 0} reporting</small>
                  <b>{outboxCoverageComplete ? summary?.pending_outbox_events ?? 0 : '—'}<small>pending</small></b>
                </button>
              </div>
              <div className="obs-flow-connector obs-event-connector" aria-hidden="true"><span>KAFKA</span><i /></div>
              <div className="obs-flow-stage obs-broker-stage">
                <span className="obs-stage-label">04 / EVENT BUS</span>
                {componentById.has('kafka') && <ServiceNode component={componentById.get('kafka')!} selected={selectedId === 'kafka'} onSelect={setSelectedId} />}
              </div>
              <div className="obs-flow-connector obs-event-connector" aria-hidden="true"><span>CONSUME</span><i /></div>
              <div className="obs-flow-stage obs-consumer-stage">
                <span className="obs-stage-label">05 / CONSUMERS</span>
                {consumers.map((component) => <ServiceNode key={component.id} component={component} selected={selectedId === component.id} onSelect={setSelectedId} />)}
              </div>
            </div>
            <div className="obs-sidecar-lane">
              <span>REQUEST CONTROL / RATE LIMIT + IDEMPOTENCY</span>
              {componentById.has('redis') && <ServiceNode component={componentById.get('redis')!} selected={selectedId === 'redis'} onSelect={setSelectedId} />}
            </div>
            <div className="obs-map-legend"><span><i className="legend-http" />Synchronous request</span><span><i className="legend-event" />Asynchronous event path</span><small>Topology describes configured application flow; health is sampled from each component.</small></div>
          </section>

          {selectedComponent && (
            <section className="obs-selected-detail" aria-live="polite" aria-label={`${selectedComponent.name} details`}>
              <div className="obs-selected-icon">{Icons.observability}</div>
              <div className="obs-selected-copy"><span>SELECTED COMPONENT</span><strong>{selectedComponent.name}</strong><small>{selectedComponent.detail ?? 'Probe completed without an error.'}</small></div>
              <StatePill status={selectedComponent.status} />
              <div className="obs-selected-latency"><b>{formatLatency(selectedComponent.latency_ms)}</b><small>last probe</small></div>
              {selectedComponent.outbox && <div className="obs-selected-latency"><b>{selectedComponent.outbox.dead_letters ?? '—'}</b><small>dead letters</small></div>}
              {selectedComponent.consumer && <div className="obs-selected-latency"><b>{selectedComponent.consumer.lag ?? '—'}</b><small>records behind · sampled</small></div>}
              {selectedComponent.consumer && <div className="obs-selected-latency"><b>{selectedComponent.consumer.dead_letters ?? '—'}</b><small>DLQ since start</small></div>}
              {selectedComponent.dlq_retained_records !== undefined && <div className="obs-selected-latency"><b>{selectedComponent.dlq_retained_records ?? '—'}</b><small>records retained in Kafka DLQ</small></div>}
            </section>
          )}

          <div className="obs-workbench-grid">
            <section className="card obs-outbox-panel" aria-labelledby="obs-outbox-title">
              <div className="card-header obs-section-header">
                <div><p className="obs-section-kicker">RELIABLE MESSAGING / 02</p><h2 className="card-title" id="obs-outbox-title">Transactional outbox fleet</h2><p className="card-subtitle">Queue counts come from each service’s health/outbox endpoint.</p></div>
                <span className="obs-table-count">{outboxSources.length} sources</span>
              </div>
              <div className="table-wrap obs-outbox-table-wrap">
                <table className="data-table obs-outbox-table">
                  <thead><tr><th>Source service</th><th>Pending</th><th>Dead letters</th><th>Oldest pending</th><th>Workflow callbacks pending</th><th>Callback dead letters</th><th>Oldest callback</th><th>Probe</th></tr></thead>
                  <tbody>
                    {outboxSources.map((component) => {
                      const queue = component.outbox!
                      const age = queue.oldest_pending_age_seconds
                      return (
                        <tr key={component.id}>
                          <td><button type="button" className="obs-source-link" onClick={() => setSelectedId(component.id)}>{component.name}</button></td>
                          <td>{queue.pending ?? '—'}</td>
                          <td><span className={queue.dead_letters ? 'obs-dead-count is-alert' : 'obs-dead-count'}>{queue.dead_letters ?? '—'}</span></td>
                          <td>{age === null ? '—' : `${Math.round(age)} sec`}</td>
                          <td>{queue.workflow_callbacks_pending ?? '—'}</td>
                          <td><span className={queue.workflow_callbacks_dead_letters ? 'obs-dead-count is-alert' : 'obs-dead-count'}>{queue.workflow_callbacks_dead_letters ?? '—'}</span></td>
                          <td>{queue.workflow_callbacks_oldest_age_seconds == null ? '—' : `${Math.round(queue.workflow_callbacks_oldest_age_seconds)} sec`}</td>
                          <td><StatePill status={queue.status} /></td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              {!outboxCoverageComplete && <p className="obs-coverage-note">Some queue probes did not return. Dashes mean unknown, not zero.</p>}
            </section>

            <section className="card obs-trace-panel" aria-labelledby="obs-trace-title">
              <div className="card-header obs-section-header">
                <div><p className="obs-section-kicker">ENTITY TRACE / 03</p><h2 className="card-title" id="obs-trace-title">Follow a business record</h2><p className="card-subtitle">Query recorded audit events by entity type and record ID.</p></div>
              </div>
              <form className="obs-trace-form" onSubmit={traceEntity}>
                <label><span>Entity type</span><select className="input" value={entityType} onChange={(event) => setEntityType(event.target.value)}>{ENTITY_TYPES.map((type) => <option key={type} value={type}>{type.replace(/_/g, ' ')}</option>)}</select></label>
                <label><span>Record ID</span><input className="input" value={entityId} onChange={(event) => setEntityId(event.target.value)} placeholder="Paste the record ID" autoComplete="off" /></label>
                <button className="btn obs-trace-submit" type="submit" disabled={traceLoading || !entityId.trim()}>{traceLoading ? 'Tracing…' : 'Trace record'}<span aria-hidden="true">↗</span></button>
              </form>
              {traceError && <p className="obs-trace-error" role="alert">{traceError}</p>}
              {traceEvents === null ? (
                <div className="obs-trace-empty"><span aria-hidden="true">⌕</span><b>Start an entity trace</b><small>Use the record ID from its detail URL to inspect recorded changes.</small></div>
              ) : traceEvents.length === 0 ? (
                <div className="obs-trace-empty"><span aria-hidden="true">∅</span><b>No audit events found</b><small>Check the entity type and record ID, then try again.</small></div>
              ) : (
                <div className="obs-trace-results">
                  <div className="obs-trace-result-heading"><strong>{traceEvents.length} recorded events</strong><span>{entityType} · {entityId}</span></div>
                  <ol className="obs-audit-timeline">{traceEvents.map((event) => <AuditEvent key={event.id} event={event} />)}</ol>
                </div>
              )}
            </section>
          </div>

          {canReviewCallbacks && (
            <section className="card obs-callback-panel" aria-labelledby="obs-callback-title">
              <div className="card-header obs-section-header">
                <div>
                  <p className="obs-section-kicker">FORWARD RECOVERY / ADMIN QUEUE</p>
                  <h2 className="card-title" id="obs-callback-title">Workflow callback dead letters</h2>
                  <p className="card-subtitle">The workflow decision is already saved; replay retries delivery to its owning document service.</p>
                </div>
                <button type="button" className="btn btn-sm" onClick={() => void refreshCallbackDeadLetters()} disabled={callbackLoading}>
                  {callbackLoading ? 'Refreshing…' : 'Refresh queue'}
                </button>
              </div>
              {callbackNotice && <p className="alert alert-success" role="status">{callbackNotice}</p>}
              {callbackError && <p className="alert alert-danger" role="alert">{callbackError}</p>}
              {callbackLoading && callbackDeadLetters.length === 0 ? (
                <LoadingState label="Loading workflow callback dead letters…" />
              ) : callbackDeadLetters.length === 0 ? (
                <p className="obs-callback-empty">No workflow status callbacks are waiting for operator recovery.</p>
              ) : (
                <div className="table-wrap obs-outbox-table-wrap">
                  <table className="data-table obs-outbox-table">
                    <thead><tr><th>Document</th><th>Decision</th><th>Attempts</th><th>Last error</th><th>Queued</th><th>Action</th></tr></thead>
                    <tbody>
                      {callbackDeadLetters.map((delivery) => (
                        <tr key={delivery.id}>
                          <td><strong>{delivery.document_type}</strong><small className="obs-callback-document-id">{delivery.document_id}</small></td>
                          <td>{delivery.workflow_status}</td>
                          <td>{delivery.attempts}</td>
                          <td>{delivery.last_error_type ?? 'Unknown error'}</td>
                          <td>{delivery.created_at ? formatDate(delivery.created_at) : '—'}</td>
                          <td>{canReplayCallbacks ? (
                            <button type="button" className="btn btn-sm" disabled={replayingDeliveryId !== null} onClick={() => void replayCallback(delivery)}>
                              {replayingDeliveryId === delivery.id ? 'Queueing…' : 'Replay'}
                            </button>
                          ) : <span className="obs-callback-admin-note">Admin replay required</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          <p className="obs-footnote">Consumer lag is sampled from broker end offsets and the consumer group’s committed offsets; it is approximate and can be unknown during startup. A handler is retried three times, then the original event is written to the consumer DLQ before its source offset is committed. If the DLQ write or offset commit fails, the source event is replayed and duplicate DLQ records are possible. This is not an exactly-once or high-availability guarantee; broker reachability is still a TCP probe.</p>
        </>
      ) : null}
    </div>
  )
}
