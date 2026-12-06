import { FormEvent, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { operationsApi } from '@/api/modules'
import { useAuth } from '@/context/AuthContext'
import { useAsync } from '@/hooks/useAsync'
import { useLocale } from '@/context/LocaleContext'
import { useToast } from '@/context/ToastContext'
import { EmptyState, PageHeader, StatusBadge } from '@/components/ui'
import type { MessageKey } from '@/i18n/messages'
import type { LogisticsLocation, QuoteRequest, QuoteRequestStatus } from '@/types/domain'
import './quote-requests.css'

function isoToday() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
}

function formatDate(value: string) {
  const date = new Date(`${value.slice(0, 10)}T00:00:00`)
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en', { dateStyle: 'medium' }).format(date)
}

function formatCargoMeasure(value: number) {
  return new Intl.NumberFormat('en', { maximumFractionDigits: 3 }).format(value)
}

function formatQuoteCargoDetails(request: QuoteRequest, t: (key: MessageKey) => string) {
  const measurements = [
    request.package_count ? `${formatCargoMeasure(request.package_count)} packages` : null,
    request.gross_weight_kg != null ? `${formatCargoMeasure(request.gross_weight_kg)} kg gross` : null,
    request.volume_cbm != null ? `${formatCargoMeasure(request.volume_cbm)} m³` : null,
    request.special_handling_instructions
      ? `${t('quotes.specialHandling')}: ${request.special_handling_instructions}`
      : null,
  ].filter((item): item is string => Boolean(item))
  const dangerousGoodsKey = request.dangerous_goods_status === 'YES'
    ? 'quotes.dangerousGoodsYes'
    : request.dangerous_goods_status === 'NO'
      ? 'quotes.dangerousGoodsNo'
      : 'quotes.dangerousGoodsUnknown'
  const measurementSummary = measurements.length > 0
    ? measurements.join(' · ')
    : t('quotes.noMeasurements')
  return `${measurementSummary} · ${t('quotes.dangerousGoods')}: ${t(dangerousGoodsKey)}`
}

function LocationSearch({
  id,
  label,
  help,
  resetKey,
  onSelect,
}: {
  id: string
  label: string
  help: string
  resetKey: number
  onSelect: (code: string) => void
}) {
  const { t } = useLocale()
  const onSelectRef = useRef(onSelect)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<LogisticsLocation | null>(null)
  const [results, setResults] = useState<LogisticsLocation[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  onSelectRef.current = onSelect

  useEffect(() => {
    setQuery('')
    setSelected(null)
    setResults([])
    setError('')
    onSelectRef.current('')
  }, [resetKey])

  useEffect(() => {
    const term = query.trim()
    if (!selected && term.length >= 2) {
      let current = true
      const timer = window.setTimeout(() => {
        setLoading(true)
        setError('')
        operationsApi.listLocations({ q: term, limit: 8 })
          .then((response) => { if (current) setResults(response.data) })
          .catch((reason) => {
            if (current) setError(reason instanceof Error ? reason.message : t('error.unknown'))
          })
          .finally(() => { if (current) setLoading(false) })
      }, 220)
      return () => {
        current = false
        window.clearTimeout(timer)
      }
    }
    setResults([])
    setLoading(false)
    return undefined
  }, [query, selected, t])

  function choose(location: LogisticsLocation) {
    setSelected(location)
    setQuery(`${location.code} · ${location.name}, ${location.country_code}`)
    setResults([])
    setError('')
    onSelectRef.current(location.code)
  }

  return (
    <div className="form-field quote-location-field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        className="input"
        value={query}
        autoComplete="off"
        aria-controls={results.length > 0 ? `${id}-results` : undefined}
        aria-expanded={results.length > 0}
        onChange={(event) => {
          setQuery(event.target.value)
          setSelected(null)
          onSelectRef.current('')
        }}
        placeholder="Search city, port or code"
        required
      />
      <small>{selected ? `${selected.name}, ${selected.country_name} · ${selected.code}` : help}</small>
      {loading && <small role="status">{t('quotes.locationSearching')}</small>}
      {error && <small className="quote-field-error" role="alert">{error}</small>}
      {results.length > 0 && (
        <div className="quote-location-results" id={`${id}-results`} role="group" aria-label={`${label} matches`}>
          {results.map((location) => (
            <button
              key={location.code}
              type="button"
              onClick={() => choose(location)}
            >
              <span><strong>{location.name}</strong><small>{location.country_name}</small></span>
              <code>{location.code}</code>
            </button>
          ))}
        </div>
      )}
      {!loading && !error && query.trim().length >= 2 && !selected && results.length === 0 && (
        <small>{t('quotes.locationNoResults')}</small>
      )}
    </div>
  )
}

const statusOptions: Record<QuoteRequestStatus, QuoteRequestStatus[]> = {
  NEW: ['UNDER_REVIEW', 'CLOSED'],
  UNDER_REVIEW: ['RESPONDED', 'CLOSED'],
  RESPONDED: ['CLOSED'],
  CLOSED: [],
}

const quoteModes: QuoteRequest['transport_mode'][] = ['SEA', 'AIR', 'ROAD', 'RAIL', 'MULTIMODAL']

function initialQuoteMode(value: string | null): QuoteRequest['transport_mode'] {
  return quoteModes.find((mode) => mode === value) ?? 'SEA'
}

export default function QuoteRequestsPage() {
  const [searchParams] = useSearchParams()
  const { user, hasRole } = useAuth()
  const { t } = useLocale()
  const { showToast } = useToast()
  const isCustomer = hasRole('CUSTOMER')
  const canRespond = hasRole('SALES_STAFF', 'SALES_MANAGER', 'ADMIN')
  const requests = useAsync(
    async () => (await operationsApi.listQuoteRequests()).data,
    [user?.subject],
  )
  const [originCode, setOriginCode] = useState('')
  const [destinationCode, setDestinationCode] = useState('')
  const [mode, setMode] = useState<QuoteRequest['transport_mode']>(() => initialQuoteMode(searchParams.get('mode')))
  const [readyDate, setReadyDate] = useState(isoToday)
  const [cargo, setCargo] = useState('')
  const [packageCount, setPackageCount] = useState('')
  const [grossWeightKg, setGrossWeightKg] = useState('')
  const [volumeCbm, setVolumeCbm] = useState('')
  const [dangerousGoodsStatus, setDangerousGoodsStatus] = useState<QuoteRequest['dangerous_goods_status']>('UNKNOWN')
  const [specialHandling, setSpecialHandling] = useState('')
  const [locationResetKey, setLocationResetKey] = useState(0)
  const [saving, setSaving] = useState(false)
  const [selectedRequest, setSelectedRequest] = useState<QuoteRequest | null>(null)
  const [nextStatus, setNextStatus] = useState<QuoteRequestStatus>('UNDER_REVIEW')
  const [responseNote, setResponseNote] = useState('')
  const [updating, setUpdating] = useState(false)

  async function submitRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      await operationsApi.createQuoteRequest({
        origin_location_code: originCode,
        destination_location_code: destinationCode,
        transport_mode: mode,
        ready_date: readyDate,
        cargo_description: cargo.trim(),
        package_count: packageCount ? Number(packageCount) : null,
        gross_weight_kg: grossWeightKg ? Number(grossWeightKg) : null,
        volume_cbm: volumeCbm ? Number(volumeCbm) : null,
        dangerous_goods_status: dangerousGoodsStatus,
        special_handling_instructions: specialHandling.trim() || null,
      })
      setCargo('')
      setPackageCount('')
      setGrossWeightKg('')
      setVolumeCbm('')
      setDangerousGoodsStatus('UNKNOWN')
      setSpecialHandling('')
      setReadyDate(isoToday())
      setLocationResetKey((key) => key + 1)
      showToast('success', t('quotes.created'))
      await requests.reload()
    } catch (reason) {
      showToast('error', t('toast.createFailed'), reason instanceof Error ? reason.message : t('error.unknown'))
    } finally {
      setSaving(false)
    }
  }

  function startReview(request: QuoteRequest) {
    setSelectedRequest(request)
    setNextStatus(statusOptions[request.status][0] ?? request.status)
    setResponseNote(request.response_note ?? '')
  }

  async function updateRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedRequest) return
    if (nextStatus === 'RESPONDED' && !responseNote.trim()) {
      showToast('error', t('quotes.responseRequired'))
      return
    }
    setUpdating(true)
    try {
      const response = await operationsApi.updateQuoteRequest(selectedRequest.id, {
        status: nextStatus,
        response_note: responseNote.trim() || null,
      })
      setSelectedRequest(response.data)
      setNextStatus(statusOptions[response.data.status][0] ?? response.data.status)
      showToast('success', t('quotes.updated'))
      await requests.reload()
    } catch (reason) {
      showToast('error', t('toast.updateFailed'), reason instanceof Error ? reason.message : t('error.unknown'))
    } finally {
      setUpdating(false)
    }
  }

  return (
    <div className="page-enter quote-requests-page">
      <PageHeader
        eyebrow="COMMERCIAL · CUSTOMER INTAKE"
        title={t('page.quotes.title')}
        subtitle={t('page.quotes.subtitle')}
      />

      {isCustomer && (
        <section className="card quote-request-form-card" aria-labelledby="quote-request-form-title">
          <div className="card-header">
            <div>
              <h2 className="card-title" id="quote-request-form-title">Send a freight brief</h2>
              <p className="card-subtitle">Tell Sales what you need moved and where it needs to go.</p>
            </div>
          </div>
          <div className="alert alert-info quote-request-notice" role="note">
            {t('quotes.customerNotice')}
          </div>
          <form className="form-grid quote-request-form" onSubmit={(event) => void submitRequest(event)}>
            <div className="form-grid-2 quote-route-fields">
              <LocationSearch id="quote-origin" label={t('quotes.origin')} help={t('quotes.locationHelp')} resetKey={locationResetKey} onSelect={setOriginCode} />
              <LocationSearch id="quote-destination" label={t('quotes.destination')} help={t('quotes.locationHelp')} resetKey={locationResetKey} onSelect={setDestinationCode} />
            </div>
            {originCode && destinationCode && originCode === destinationCode && (
              <div className="alert alert-error" role="alert">Origin and destination must be different locations.</div>
            )}
            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="quote-mode">{t('quotes.transportMode')}</label>
                <select id="quote-mode" className="input" value={mode} onChange={(event) => setMode(event.target.value as QuoteRequest['transport_mode'])}>
                  <option value="SEA">Ocean freight</option><option value="AIR">Air freight</option>
                  <option value="ROAD">Road freight</option><option value="RAIL">Rail freight</option>
                  <option value="MULTIMODAL">Multimodal</option>
                </select>
              </div>
              <div className="form-field">
                <label htmlFor="quote-ready-date">{t('quotes.readyDate')}</label>
                <input id="quote-ready-date" className="input" type="date" min={isoToday()} required value={readyDate} onChange={(event) => setReadyDate(event.target.value)} />
              </div>
            </div>
            <div className="form-field">
              <label htmlFor="quote-cargo">{t('quotes.cargo')}</label>
              <textarea id="quote-cargo" className="input" rows={4} minLength={10} maxLength={2000} required value={cargo} onChange={(event) => setCargo(event.target.value)} placeholder="Cargo type, commodity or product details…" />
              <small>{t('quotes.cargoHelp')}</small>
            </div>
            <div className="form-grid-2 quote-cargo-fields">
              <div className="form-field">
                <label htmlFor="quote-package-count">{t('quotes.packageCount')}</label>
                <input id="quote-package-count" className="input" type="number" min="1" max="100000" step="1" value={packageCount} onChange={(event) => setPackageCount(event.target.value)} />
              </div>
              <div className="form-field">
                <label htmlFor="quote-gross-weight">{t('quotes.grossWeight')}</label>
                <input id="quote-gross-weight" className="input" type="number" min="0.001" max="9999999.999" step="0.001" value={grossWeightKg} onChange={(event) => setGrossWeightKg(event.target.value)} />
              </div>
              <div className="form-field">
                <label htmlFor="quote-volume">{t('quotes.volume')}</label>
                <input id="quote-volume" className="input" type="number" min="0.001" max="9999999.999" step="0.001" value={volumeCbm} onChange={(event) => setVolumeCbm(event.target.value)} />
              </div>
              <div className="form-field">
                <label htmlFor="quote-dangerous-goods">{t('quotes.dangerousGoods')}</label>
                <select id="quote-dangerous-goods" className="input" value={dangerousGoodsStatus} onChange={(event) => setDangerousGoodsStatus(event.target.value as QuoteRequest['dangerous_goods_status'])}>
                  <option value="UNKNOWN">{t('quotes.dangerousGoodsUnknown')}</option>
                  <option value="NO">{t('quotes.dangerousGoodsNo')}</option>
                  <option value="YES">{t('quotes.dangerousGoodsYes')}</option>
                </select>
              </div>
            </div>
            <div className="form-field">
              <label htmlFor="quote-special-handling">{t('quotes.specialHandling')}</label>
              <textarea id="quote-special-handling" className="input" rows={2} maxLength={1000} value={specialHandling} onChange={(event) => setSpecialHandling(event.target.value)} />
              <small>{t('quotes.metricsHelp')}</small>
            </div>
            <div className="quote-form-actions">
              <span>Sales will review the request in this workspace.</span>
              <button className="btn" type="submit" disabled={saving || !originCode || !destinationCode || originCode === destinationCode}>
                {saving ? t('quotes.submitting') : t('quotes.submit')}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="quote-requests-section" aria-labelledby="quote-requests-list-title">
        <div className="quote-section-heading">
          <div>
            <p className="page-eyebrow">{isCustomer ? 'CUSTOMER WORKSPACE' : 'SALES WORK QUEUE'}</p>
            <h2 id="quote-requests-list-title">{isCustomer ? t('quotes.customerRequests') : t('quotes.staffQueue')}</h2>
          </div>
          <span className="quote-request-count">{requests.data?.length ?? 0}</span>
        </div>
        {requests.error && <div className="alert alert-error" role="alert">{requests.error}</div>}
        {requests.loading && <div className="card quote-request-empty">Loading quote requests…</div>}
        {!requests.loading && !requests.error && (requests.data ?? []).length === 0 && (
          <EmptyState
            title={isCustomer ? t('quotes.noRequests') : t('quotes.noQueue')}
            description={isCustomer ? t('quotes.noRequestsHelp') : t('quotes.noQueueHelp')}
          />
        )}
        <div className="quote-request-list">
          {(requests.data ?? []).map((request) => (
            <article key={request.id} className={`card quote-request-card${selectedRequest?.id === request.id ? ' selected' : ''}`}>
              <div className="quote-request-card-heading">
                <div><span>{request.customer_verified ? 'Verified customer master' : 'Legacy request · identity unverified'}</span><h3>{request.company_name}</h3></div>
                <StatusBadge status={request.status} />
              </div>
              <div className="quote-request-meta">
                <div><span>{t('quotes.route')}</span><strong>{request.origin_location_code} <i aria-hidden="true">→</i> {request.destination_location_code}</strong></div>
                <div><span>{t('quotes.transportMode')}</span><strong>{request.transport_mode}</strong></div>
                <div><span>{t('quotes.ready')}</span><strong>{formatDate(request.ready_date)}</strong></div>
                <div><span>{t('quotes.submitted')}</span><strong>{formatDate(request.created_at)}</strong></div>
              </div>
              <p className="quote-cargo-summary"><span>{t('quotes.cargoSummary')}</span>{request.cargo_description}</p>
              <div className="quote-cargo-details">
                <span>{t('quotes.cargoDetails')}</span>
                <p>{formatQuoteCargoDetails(request, t)}</p>
              </div>
              {request.response_note && <div className="quote-response-note"><span>{t('quotes.salesResponse')}</span><p>{request.response_note}</p></div>}
              {canRespond && request.status !== 'CLOSED' && (
                <div className="quote-card-actions">
                  <button className="btn btn-secondary btn-sm" type="button" onClick={() => startReview(request)}>{t('quotes.review')}</button>
                </div>
              )}
            </article>
          ))}
        </div>
      </section>

      {canRespond && selectedRequest && (
        <section className="card quote-response-editor" aria-labelledby="quote-response-editor-title">
          <div className="card-header">
            <div>
              <h2 className="card-title" id="quote-response-editor-title">Review {selectedRequest.company_name}</h2>
              <p className="card-subtitle">{selectedRequest.origin_location_code} → {selectedRequest.destination_location_code} · {selectedRequest.transport_mode}</p>
            </div>
            <button className="btn btn-secondary btn-sm" type="button" onClick={() => setSelectedRequest(null)}>Close</button>
          </div>
          <form className="form-grid" onSubmit={(event) => void updateRequest(event)}>
            {statusOptions[selectedRequest.status].length > 0 ? (
              <div className="form-field">
                <label htmlFor="quote-next-status">Next status</label>
                <select id="quote-next-status" className="input" value={nextStatus} onChange={(event) => setNextStatus(event.target.value as QuoteRequestStatus)}>
                  {statusOptions[selectedRequest.status].map((status) => <option key={status} value={status}>{status.replace(/_/g, ' ')}</option>)}
                </select>
              </div>
            ) : <StatusBadge status={selectedRequest.status} />}
            <div className="form-field">
              <label htmlFor="quote-response-note">{t('quotes.responseNote')}</label>
              <textarea id="quote-response-note" className="input" rows={3} maxLength={2000} required={nextStatus === 'RESPONDED'} value={responseNote} onChange={(event) => setResponseNote(event.target.value)} />
              <small>{t('quotes.responseHelp')}</small>
            </div>
            <div className="quote-form-actions">
              <span>Only the request status and this customer-facing note are recorded here.</span>
              <button className="btn" type="submit" disabled={updating || statusOptions[selectedRequest.status].length === 0}>
                {updating ? 'Saving…' : t('quotes.update')}
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  )
}
