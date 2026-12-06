import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { operationsApi } from '@/api/modules'
import { PageCreateToggle, PageHeader, StatCard, StatusBadge } from '@/components/ui'
import { Icons } from '@/components/ui/icons'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { useToast } from '@/context/ToastContext'
import { useAsync } from '@/hooks/useAsync'
import { formatDate, formatNumber, tStatus } from '@/i18n/helpers'
import type { CustomerShipment, CustomerShipmentEvent, CustomerShipmentPage, Shipment, ShipmentClaim, ShipmentDocument, ShipmentEvent, ShipmentMilestone, ShipmentWeatherRisk } from '@/types/domain'
import { ReeferTelemetryPanel } from './ReeferTelemetryPanel'
import './styles/shipments-page.css'
import './styles/shipment-list.css'
import './styles/shipment-detail.css'
import './styles/shipment-integrations.css'
import './styles/shipment-customer-workflows.css'
import './styles/shipment-responsive.css'

type ShipmentFilter = 'ALL' | 'PLANNED' | 'IN_TRANSIT' | 'AT_RISK' | 'DELIVERED'
const claimNextStatuses: Record<ShipmentClaim['status'], ShipmentClaim['status'][]> = {
  OPEN: ['UNDER_REVIEW', 'NEED_INFORMATION', 'RESOLVED', 'REJECTED'],
  UNDER_REVIEW: ['NEED_INFORMATION', 'RESOLVED', 'REJECTED'],
  NEED_INFORMATION: ['UNDER_REVIEW', 'RESOLVED', 'REJECTED'],
  RESOLVED: [],
  REJECTED: [],
}

function addDays(days: number) {
  const value = new Date()
  value.setDate(value.getDate() + days)
  return value
}

function toLocalInput(value: Date) {
  const local = new Date(value.getTime() - value.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

function toIso(value: string) {
  return new Date(value).toISOString()
}

function defaultShipmentForm() {
  return {
    shipment_reference: '',
    carrier_name: '',
    tracking_reference: '',
    transport_mode: 'NOT_SPECIFIED' as const,
    customer_reference: '',
    origin_location_code: '',
    destination_location_code: '',
    planned_departure_at: toLocalInput(addDays(1)),
    planned_arrival_at: toLocalInput(addDays(5)),
    priority: 'STANDARD' as const,
  }
}

function defaultEventForm() {
  return {
    event_type: 'TRANSPORT' as const,
    event_classifier_code: 'ACT' as const,
    event_code: 'DEPA',
    milestone: 'DEPARTED' as ShipmentMilestone,
    event_datetime: toLocalInput(new Date()),
    event_location_code: '',
    description: '',
    provider_event_id: '',
  }
}

function isAtRisk(shipment: Pick<Shipment, 'risk_level'>) {
  return shipment.risk_level === 'WATCH' || shipment.risk_level === 'LATE' || shipment.risk_level === 'EXCEPTION'
}

function initialShipmentFilter(value: string | null): ShipmentFilter {
  return value === 'AT_RISK' ? 'AT_RISK' : 'ALL'
}

function isStaffShipmentEvent(event: ShipmentEvent | CustomerShipmentEvent): event is ShipmentEvent {
  return 'source_provider' in event
}

function csvCell(value: unknown) {
  let text = String(value ?? '')
  if (/^[\s]*[=+\-@]/.test(text)) text = `'${text}`
  return `"${text.replace(/"/g, '""')}"`
}

export default function ShipmentsPage() {
  const [searchParams] = useSearchParams()
  const { hasRole } = useAuth()
  const isCustomer = hasRole('CUSTOMER')
  const isAdmin = hasRole('ADMIN')
  const canManage = hasRole('OPERATIONS', 'ADMIN')
  const canSeeWeatherRisk = hasRole('OPERATIONS', 'DIRECTOR', 'ADMIN')
  const { t, locale } = useLocale()
  const { showToast } = useToast()
  const [createOpen, setCreateOpen] = useState(false)
  const [eventOpen, setEventOpen] = useState(false)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filter, setFilter] = useState<ShipmentFilter>(() => initialShipmentFilter(searchParams.get('filter')))
  const [search, setSearch] = useState(() => searchParams.get('q') ?? '')
  const [query, setQuery] = useState(() => searchParams.get('q')?.trim() ?? '')
  const [locationQuery, setLocationQuery] = useState('')
  const [locationSearch, setLocationSearch] = useState('')
  const [shipmentForm, setShipmentForm] = useState(defaultShipmentForm)
  const [eventForm, setEventForm] = useState(defaultEventForm)
  const [savingShipment, setSavingShipment] = useState(false)
  const [savingEvent, setSavingEvent] = useState(false)
  const [syncingCarrier, setSyncingCarrier] = useState(false)
  const [savingCustomerAccess, setSavingCustomerAccess] = useState(false)
  const [customerSubject, setCustomerSubject] = useState('')
  const [verificationNote, setVerificationNote] = useState('')
  const [weatherRisk, setWeatherRisk] = useState<ShipmentWeatherRisk | null>(null)
  const [weatherRiskError, setWeatherRiskError] = useState('')
  const [loadingWeatherRisk, setLoadingWeatherRisk] = useState(false)
  const [claimType, setClaimType] = useState<ShipmentClaim['claim_type']>('OTHER')
  const [claimDescription, setClaimDescription] = useState('')
  const [savingClaim, setSavingClaim] = useState(false)
  const [claimActionId, setClaimActionId] = useState<string | null>(null)
  const [resolutionNotes, setResolutionNotes] = useState<Record<string, string>>({})
  const [documentType, setDocumentType] = useState<ShipmentDocument['document_type']>('OTHER')
  const [documentFile, setDocumentFile] = useState<File | null>(null)
  const [uploadingDocument, setUploadingDocument] = useState(false)
  const [customerRows, setCustomerRows] = useState<CustomerShipment[]>([])
  const [customerNextOffset, setCustomerNextOffset] = useState<number | null>(null)
  const [customerHasMore, setCustomerHasMore] = useState(false)
  const [loadingCustomerMore, setLoadingCustomerMore] = useState(false)
  const [customerMoreError, setCustomerMoreError] = useState('')
  const weatherRequestId = useRef(0)

  useEffect(() => {
    const timeout = window.setTimeout(() => setQuery(search.trim()), 250)
    return () => window.clearTimeout(timeout)
  }, [search])

  useEffect(() => {
    const timeout = window.setTimeout(() => setLocationQuery(locationSearch.trim()), 250)
    return () => window.clearTimeout(timeout)
  }, [locationSearch])

  const shipments = useAsync(
    async () => isCustomer
      ? (await operationsApi.listCustomerShipments({ q: query.length >= 2 ? query : undefined, limit: 50, offset: 0 })).data
      : (await operationsApi.listShipments({ q: query.length >= 2 ? query : undefined, limit: 200 })).data,
    [isCustomer ? `customer-${query}` : query],
  )
  const firstCustomerPage = isCustomer && shipments.data && !Array.isArray(shipments.data)
    ? shipments.data as CustomerShipmentPage
    : null
  useEffect(() => {
    if (!firstCustomerPage) return
    setCustomerRows(firstCustomerPage.items)
    setCustomerNextOffset(firstCustomerPage.next_offset)
    setCustomerHasMore(firstCustomerPage.has_more)
    setCustomerMoreError('')
  }, [firstCustomerPage])
  const integrations = useAsync(
    async () => isCustomer
      ? { fedex_enabled: false, fedex_environment: 'sandbox' as const, synchronization_mode: 'operator-triggered' as const }
      : (await operationsApi.getShipmentIntegrations()).data,
    [isCustomer],
  )
  const locations = useAsync(
    async () => isCustomer ? [] : (await operationsApi.listLocations({
      q: locationQuery.trim().length >= 2 ? locationQuery.trim() : undefined,
      limit: 50,
    })).data,
    [locationQuery, isCustomer],
  )
  const detail = useAsync(
    async () => {
      if (!selectedId) return null
      return isCustomer
        ? (await operationsApi.getCustomerShipment(selectedId)).data
        : (await operationsApi.getShipment(selectedId)).data
    },
    [selectedId, isCustomer],
  )
  const customerAccess = useAsync(
    async () => selectedId && isAdmin
      ? (await operationsApi.getShipmentCustomerAccess(selectedId)).data
      : null,
    [selectedId, isAdmin],
  )
  const claims = useAsync(
    async () => isCustomer || canManage
      ? (await operationsApi.listShipmentClaims()).data
      : [],
    [isCustomer, canManage],
  )
  const documents = useAsync(
    async () => selectedId
      ? (await operationsApi.listShipmentDocuments(selectedId)).data
      : [],
    [selectedId],
  )

  const rows: Shipment[] = isCustomer
    ? customerRows
    : Array.isArray(shipments.data) ? shipments.data : []
  const loadMoreCustomerShipments = async () => {
    if (customerNextOffset === null || loadingCustomerMore) return
    setLoadingCustomerMore(true)
    setCustomerMoreError('')
    try {
      const page = (await operationsApi.listCustomerShipments({
        q: query.length >= 2 ? query : undefined,
        limit: 50,
        offset: customerNextOffset,
      })).data
      setCustomerRows((current) => {
        const merged = new Map(current.map((shipment) => [shipment.id, shipment]))
        for (const shipment of page.items) merged.set(shipment.id, shipment)
        return [...merged.values()]
      })
      setCustomerNextOffset(page.next_offset)
      setCustomerHasMore(page.has_more)
    } catch {
      setCustomerMoreError(t('shipments.moreError'))
    } finally {
      setLoadingCustomerMore(false)
    }
  }
  const locationReferenceCodes = useMemo(
    () => [...new Set([
      ...rows.flatMap((shipment) => [shipment.origin_location_code, shipment.destination_location_code]),
      ...(detail.data?.events ?? []).map((event) => event.event_location_code).filter((code): code is string => Boolean(code)),
    ])].sort(),
    [rows, detail.data],
  )
  const locationReferences = useAsync(
    async () => locationReferenceCodes.length
      ? (await operationsApi.listLocationsByCodes(locationReferenceCodes)).data
      : [],
    [locationReferenceCodes.join(',')],
  )
  const matchingRows = useMemo(() => {
    if (query.length < 2) return rows
    const term = query.toLocaleLowerCase()
    return rows.filter((shipment) => [
      shipment.shipment_reference,
      shipment.tracking_reference,
      shipment.carrier_name,
      shipment.origin_location_code,
      shipment.destination_location_code,
    ].some((value) => value.toLocaleLowerCase().includes(term)))
  }, [rows, query])
  const filtered = useMemo(() => matchingRows.filter((shipment) => {
    if (filter === 'ALL') return true
    if (filter === 'AT_RISK') return isAtRisk(shipment)
    if (filter === 'DELIVERED') return shipment.status === 'DELIVERED'
    return shipment.status === filter
  }), [matchingRows, filter])
  const selected = detail.data?.shipment.id === selectedId ? detail.data : null
  const selectedCustomerSubject = customerAccess.data?.customer_user_id ?? ''
  useEffect(() => {
    setCustomerSubject(customerAccess.loading ? '' : selectedCustomerSubject)
  }, [selectedId, selectedCustomerSubject, customerAccess.loading])

  useEffect(() => {
    setVerificationNote('')
  }, [selectedId])

  useEffect(() => {
    weatherRequestId.current += 1
    setWeatherRisk(null)
    setWeatherRiskError('')
    setLoadingWeatherRisk(false)
  }, [selectedId])
  const locationNames = useMemo(
    () => new Map([...(locations.data ?? []), ...(locationReferences.data ?? [])].map((location) => [location.code, location.name])),
    [locations.data, locationReferences.data],
  )
  const routeLabel = (origin: string, destination: string) =>
    `${locationNames.get(origin) ?? origin}${locationNames.has(origin) ? ` (${origin})` : ''} → ${locationNames.get(destination) ?? destination}${locationNames.has(destination) ? ` (${destination})` : ''}`
  const transportModeLabel = (mode: Shipment['transport_mode']) => {
    if (mode === 'ROAD') return t('shipments.modeRoad')
    if (mode === 'RAIL') return t('shipments.modeRail')
    if (mode === 'SEA') return t('shipments.modeSea')
    if (mode === 'AIR') return t('shipments.modeAir')
    if (mode === 'MULTIMODAL') return t('shipments.modeMultimodal')
    return t('shipments.modeUnknown')
  }
  const locationLabel = (code: string | null | undefined) => {
    if (!code) return '—'
    return locationNames.has(code) ? `${locationNames.get(code)} (${code})` : code
  }

  const counts = {
    all: matchingRows.length,
    planned: matchingRows.filter((row) => row.status === 'PLANNED').length,
    transit: matchingRows.filter((row) => row.status === 'IN_TRANSIT').length,
    risk: matchingRows.filter(isAtRisk).length,
    delivered: matchingRows.filter((row) => row.status === 'DELIVERED').length,
  }

  async function submitShipment(event: FormEvent) {
    event.preventDefault()
    setSavingShipment(true)
    try {
      const result = await operationsApi.createShipment({
        ...shipmentForm,
        shipment_reference: shipmentForm.shipment_reference.trim(),
        carrier_name: shipmentForm.carrier_name.trim(),
        tracking_reference: shipmentForm.tracking_reference.trim(),
        transport_mode: shipmentForm.transport_mode,
        customer_reference: shipmentForm.customer_reference.trim() || null,
        origin_location_code: shipmentForm.origin_location_code.trim().toUpperCase(),
        destination_location_code: shipmentForm.destination_location_code.trim().toUpperCase(),
        planned_departure_at: toIso(shipmentForm.planned_departure_at),
        planned_arrival_at: toIso(shipmentForm.planned_arrival_at),
      })
      showToast('success', t('shipments.created'), result.data.shipment_reference)
      setShipmentForm(defaultShipmentForm())
      setCreateOpen(false)
      setSelectedId(result.data.id)
      await shipments.reload()
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSavingShipment(false)
    }
  }

  async function submitEvent(event: FormEvent) {
    event.preventDefault()
    if (!selectedId) return
    setSavingEvent(true)
    try {
      await operationsApi.addShipmentEvent(selectedId, {
        ...eventForm,
        event_code: eventForm.event_code.trim().toUpperCase(),
        event_datetime: toIso(eventForm.event_datetime),
        event_location_code: eventForm.event_location_code.trim().toUpperCase() || null,
        description: eventForm.description.trim(),
        provider_event_id: eventForm.provider_event_id.trim() || null,
      })
      showToast('success', t('shipments.eventRecorded'))
      setEventForm(defaultEventForm())
      setEventOpen(false)
      await Promise.all([detail.reload(), shipments.reload()])
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSavingEvent(false)
    }
  }

  async function syncFedex() {
    if (!selectedId) return
    setSyncingCarrier(true)
    try {
      const result = await operationsApi.syncFedexShipment(selectedId)
      const summary = t('shipments.syncResult')
        .replace('{received}', String(result.data.events_received))
        .replace('{added}', String(result.data.events_added))
      showToast('success', t('shipments.syncCarrier'), summary)
      await Promise.all([detail.reload(), shipments.reload()])
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSyncingCarrier(false)
    }
  }

  async function checkDestinationWeather() {
    if (!selectedId) return
    const requestId = ++weatherRequestId.current
    setLoadingWeatherRisk(true)
    setWeatherRiskError('')
    setWeatherRisk(null)
    try {
      const result = await operationsApi.getShipmentWeatherRisk(selectedId)
      if (requestId === weatherRequestId.current) setWeatherRisk(result.data)
    } catch (error) {
      if (requestId === weatherRequestId.current) {
        setWeatherRiskError(error instanceof Error ? error.message : t('shipments.weatherFailed'))
      }
    } finally {
      if (requestId === weatherRequestId.current) setLoadingWeatherRisk(false)
    }
  }

  async function saveCustomerAccess(event: FormEvent) {
    event.preventDefault()
    if (!selectedId) return
    setSavingCustomerAccess(true)
    try {
      await operationsApi.updateShipmentCustomerAccess(selectedId, {
        customer_user_id: customerSubject.trim() || null,
        verification_note: verificationNote.trim(),
      })
      showToast('success', t('shipments.customerAccessSaved'))
      setVerificationNote('')
      await Promise.all([detail.reload(), shipments.reload()])
      await customerAccess.reload()
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSavingCustomerAccess(false)
    }
  }

  async function submitClaim(event: FormEvent) {
    event.preventDefault()
    if (!selectedId) return
    setSavingClaim(true)
    try {
      await operationsApi.createShipmentClaim(selectedId, {
        claim_type: claimType,
        description: claimDescription.trim(),
      })
      showToast('success', t('shipments.claimSubmitted'))
      setClaimDescription('')
      setClaimType('OTHER')
      await claims.reload()
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setSavingClaim(false)
    }
  }

  async function changeClaimStatus(claim: ShipmentClaim, status: ShipmentClaim['status']) {
    setClaimActionId(claim.id)
    try {
      await operationsApi.updateShipmentClaim(claim.id, {
        status,
        resolution_note: resolutionNotes[claim.id] ?? claim.resolution_note ?? null,
      })
      showToast('success', t('shipments.claimUpdated'))
      await claims.reload()
    } catch (error) {
      showToast('error', t('toast.actionFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setClaimActionId(null)
    }
  }

  async function uploadDocument(event: FormEvent) {
    event.preventDefault()
    if (!selectedId || !documentFile) return
    setUploadingDocument(true)
    try {
      await operationsApi.uploadShipmentDocument(selectedId, documentType, documentFile)
      showToast('success', t('shipments.documentUploaded'), documentFile.name)
      setDocumentFile(null)
      const input = document.getElementById('shipment-document-file') as HTMLInputElement | null
      if (input) input.value = ''
      await documents.reload()
    } catch (error) {
      showToast('error', t('toast.createFailed'), error instanceof Error ? error.message : t('error.unknown'))
    } finally {
      setUploadingDocument(false)
    }
  }

  async function downloadDocument(documentRow: ShipmentDocument) {
    try {
      const blob = await operationsApi.downloadShipmentDocument(documentRow.id)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = documentRow.file_name
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      showToast('error', t('toast.actionFailed'), error instanceof Error ? error.message : t('error.unknown'))
    }
  }

  function filters(): { id: ShipmentFilter; label: string; count: number }[] {
    return [
      { id: 'ALL', label: t('shipments.all'), count: counts.all },
      { id: 'PLANNED', label: t('shipments.planned'), count: counts.planned },
      { id: 'IN_TRANSIT', label: t('shipments.inTransit'), count: counts.transit },
      { id: 'AT_RISK', label: t('shipments.atRisk'), count: counts.risk },
      { id: 'DELIVERED', label: t('shipments.delivered'), count: counts.delivered },
    ]
  }

  return (
    <div className="page-enter shipments-page">
      <PageHeader
        eyebrow={t('shipments.eyebrow')}
        title={t('page.shipments.title')}
        subtitle={t('page.shipments.subtitle')}
        actions={(
          <>
            {isCustomer && <button className="btn btn-secondary" type="button" onClick={() => {
              const columns = ['Shipment reference', 'Tracking reference', 'Carrier', 'Transport mode', 'Origin UN/LOCODE', 'Destination UN/LOCODE', 'Status', 'Risk', 'Planned arrival', 'Estimated arrival']
              const lines = filtered.map((row) => [row.shipment_reference, row.tracking_reference, row.carrier_name, row.transport_mode, row.origin_location_code, row.destination_location_code, row.status, row.risk_level, row.planned_arrival_at, row.estimated_arrival_at ?? ''])
              const csv = [columns, ...lines].map((line) => line.map(csvCell).join(',')).join('\r\n')
              const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }))
              const anchor = document.createElement('a')
              anchor.href = url
              anchor.download = 'customer-shipment-report.csv'
              document.body.appendChild(anchor)
              anchor.click()
              anchor.remove()
              window.setTimeout(() => URL.revokeObjectURL(url), 1000)
            }}>{t('shipments.exportLoaded')}</button>}
            {canManage && (
              <PageCreateToggle
                open={createOpen}
                panelId="shipment-create-panel"
                openLabel={t('shipments.add')}
                closeLabel={t('common.cancel')}
                onToggle={() => setCreateOpen((open) => !open)}
              />
            )}
            <button className="btn btn-secondary" type="button" onClick={() => void shipments.reload()} aria-label={t('shipments.refresh')}>
              {t('common.refresh')}
            </button>
          </>
        )}
      />

      <div className="shipment-source-notice" role="status">
        <span className="shipment-source-dot" aria-hidden="true" />
        <p>{t(isCustomer ? 'shipments.customerSourceNotice' : integrations.data?.fedex_enabled ? 'shipments.sourceNoticeFedex' : 'shipments.sourceNotice')}</p>
      </div>

      {isCustomer && (
        <section className="shipment-customer-intro" aria-labelledby="shipment-customer-intro-title">
          <div>
            <span>{t('shipments.customerIntroEyebrow')}</span>
            <h2 id="shipment-customer-intro-title">{t('shipments.customerIntroTitle')}</h2>
            <p>{t('shipments.customerIntroDescription')}</p>
          </div>
          <ol>
            <li>{t('shipments.customerIntroStep1')}</li>
            <li>{t('shipments.customerIntroStep2')}</li>
            <li>{t('shipments.customerIntroStep3')}</li>
          </ol>
        </section>
      )}

      {!isCustomer && !integrations.loading && (
        <div className={`shipment-source-notice${integrations.data?.fedex_enabled ? ' shipment-carrier-ready' : ''}`} role="status">
          <span className="shipment-source-dot" aria-hidden="true" />
          <p>{t(integrations.data?.fedex_enabled ? 'shipments.fedexConfigured' : 'shipments.fedexUnconfigured')}</p>
        </div>
      )}

      <div className="grid-stats shipment-stats">
        <StatCard label={t('shipments.metricTotal')} value={formatNumber(counts.all, locale)} icon={Icons.shipments} />
        <StatCard label={t('shipments.metricTransit')} value={formatNumber(counts.transit, locale)} icon={Icons.operations} />
        <StatCard label={t('shipments.metricRisk')} value={formatNumber(counts.risk, locale)} icon={Icons.exceptions} />
        <StatCard label={t('shipments.metricDelivered')} value={formatNumber(counts.delivered, locale)} icon={Icons.approvals} />
      </div>

      <section className="card shipment-rule-card" aria-label={t('shipments.riskRule')}>
        <span className="shipment-rule-marker" aria-hidden="true">!</span>
        <p>{t('shipments.riskRule')}</p>
      </section>

      {createOpen && (
        <section id="shipment-create-panel" className="card shipment-form-card" aria-labelledby="shipment-create-title">
          <div className="card-header">
            <div>
              <h2 className="card-title" id="shipment-create-title">{t('shipments.createTitle')}</h2>
              <p className="card-subtitle">{t('shipments.createDescription')}</p>
            </div>
          </div>
          <form className="shipment-form" onSubmit={submitShipment}>
            <datalist id="shipment-location-suggestions">
              {(locations.data ?? []).map((location) => (
                <option key={location.code} value={location.code}>{location.name}, {location.country_name}</option>
              ))}
            </datalist>
            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="shipment-reference">{t('shipments.reference')}</label>
                <input id="shipment-reference" className="input" required minLength={2} maxLength={64} value={shipmentForm.shipment_reference} onChange={(event) => setShipmentForm({ ...shipmentForm, shipment_reference: event.target.value })} placeholder="e.g. SHP-SG-2048" />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-carrier">{t('shipments.carrier')}</label>
                <input id="shipment-carrier" className="input" required minLength={2} maxLength={100} value={shipmentForm.carrier_name} onChange={(event) => setShipmentForm({ ...shipmentForm, carrier_name: event.target.value })} placeholder="Carrier name" />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-tracking-reference">{t('shipments.trackingReference')}</label>
                <input id="shipment-tracking-reference" className="input" required minLength={2} maxLength={100} value={shipmentForm.tracking_reference} onChange={(event) => setShipmentForm({ ...shipmentForm, tracking_reference: event.target.value })} />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-transport-mode">{t('shipments.transportMode')}</label>
                <select id="shipment-transport-mode" className="input" value={shipmentForm.transport_mode} onChange={(event) => setShipmentForm({ ...shipmentForm, transport_mode: event.target.value as typeof shipmentForm.transport_mode })}>
                  <option value="NOT_SPECIFIED">{t('shipments.modeUnknown')}</option>
                  <option value="ROAD">{t('shipments.modeRoad')}</option>
                  <option value="RAIL">{t('shipments.modeRail')}</option>
                  <option value="SEA">{t('shipments.modeSea')}</option>
                  <option value="AIR">{t('shipments.modeAir')}</option>
                  <option value="MULTIMODAL">{t('shipments.modeMultimodal')}</option>
                </select>
              </div>
              <div className="form-field">
                <label htmlFor="shipment-customer-reference">{t('shipments.customerReference')} <span className="shipment-optional">({t('common.optional')})</span></label>
                <input id="shipment-customer-reference" className="input" maxLength={100} value={shipmentForm.customer_reference} onChange={(event) => setShipmentForm({ ...shipmentForm, customer_reference: event.target.value })} />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-origin">{t('shipments.origin')}</label>
                <input id="shipment-origin" className="input shipment-code-input" required minLength={5} maxLength={5} list="shipment-location-suggestions" value={shipmentForm.origin_location_code} onFocus={() => setLocationSearch(shipmentForm.origin_location_code)} onChange={(event) => { setShipmentForm({ ...shipmentForm, origin_location_code: event.target.value.toUpperCase() }); setLocationSearch(event.target.value) }} placeholder="Type a name or 5-character code" />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-destination">{t('shipments.destination')}</label>
                <input id="shipment-destination" className="input shipment-code-input" required minLength={5} maxLength={5} list="shipment-location-suggestions" value={shipmentForm.destination_location_code} onFocus={() => setLocationSearch(shipmentForm.destination_location_code)} onChange={(event) => { setShipmentForm({ ...shipmentForm, destination_location_code: event.target.value.toUpperCase() }); setLocationSearch(event.target.value) }} placeholder="Type a name or 5-character code" />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-departure">{t('shipments.departure')}</label>
                <input id="shipment-departure" className="input" type="datetime-local" required value={shipmentForm.planned_departure_at} onChange={(event) => setShipmentForm({ ...shipmentForm, planned_departure_at: event.target.value })} />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-arrival">{t('shipments.arrival')}</label>
                <input id="shipment-arrival" className="input" type="datetime-local" required value={shipmentForm.planned_arrival_at} onChange={(event) => setShipmentForm({ ...shipmentForm, planned_arrival_at: event.target.value })} />
              </div>
              <div className="form-field">
                <label htmlFor="shipment-priority">{t('shipments.priority')}</label>
                <select id="shipment-priority" className="input" value={shipmentForm.priority} onChange={(event) => setShipmentForm({ ...shipmentForm, priority: event.target.value as typeof shipmentForm.priority })}>
                  <option value="STANDARD">{tStatus('STANDARD', t)}</option>
                  <option value="HIGH">{tStatus('HIGH', t)}</option>
                  <option value="CRITICAL">{tStatus('CRITICAL', t)}</option>
                </select>
              </div>
            </div>
            <div className="shipment-form-actions">
              <button className="btn btn-primary" type="submit" disabled={savingShipment}>{savingShipment ? t('common.processing') : t('shipments.add')}</button>
              <button className="btn btn-secondary" type="button" onClick={() => setCreateOpen(false)}>{t('common.cancel')}</button>
            </div>
          </form>
        </section>
      )}

      <div className={`shipment-workspace${selectedId ? ' shipment-workspace-selected' : ''}`}>
        <section className="card shipment-list-card" aria-labelledby="shipment-list-title">
          <div className="card-header shipment-list-header">
            <div>
              <h2 className="card-title" id="shipment-list-title">{t('shipments.details')}</h2>
              <p className="card-subtitle">{formatNumber(filtered.length, locale)} records in the current view · latest 200 matching records</p>
            </div>
            <label className="shipment-search">
              <span className="sr-only">{t('common.search')}</span>
              {Icons.search}
              <input className="input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder={t('shipments.search')} />
            </label>
          </div>

          <div className="shipment-filter-row" role="group" aria-label={t('shipments.all')}>
            {filters().map((item) => (
              <button key={item.id} className={`shipment-filter${filter === item.id ? ' active' : ''}`} type="button" aria-pressed={filter === item.id} onClick={() => setFilter(item.id)}>
                <span>{item.label}</span><b>{formatNumber(item.count, locale)}</b>
              </button>
            ))}
          </div>

          {shipments.loading && rows.length === 0 ? (
            <div className="shipment-loading" role="status">{t('common.loading')}</div>
          ) : shipments.error ? (
            <div className="alert alert-error" role="alert">{shipments.error}</div>
          ) : filtered.length === 0 ? (
            <div className="shipment-empty">
              <div className="shipment-empty-mark" aria-hidden="true">{Icons.shipments}</div>
              <h3>{matchingRows.length === 0 ? t('shipments.emptyTitle') : t('common.noResults')}</h3>
              <p>{matchingRows.length === 0 ? t('shipments.emptyDescription') : t('shipments.noResults')}</p>
              {matchingRows.length === 0 && canManage && <button className="btn btn-primary" type="button" onClick={() => setCreateOpen(true)}>{t('shipments.add')}</button>}
              {isCustomer && customerHasMore && <button className="btn btn-secondary" type="button" onClick={() => void loadMoreCustomerShipments()} disabled={loadingCustomerMore}>{loadingCustomerMore ? t('shipments.loadingMore') : t('shipments.loadMore')}</button>}
              {customerMoreError && <p className="shipment-inline-error" role="alert">{customerMoreError}</p>}
            </div>
          ) : (
            <>
              <div className="shipment-table-scroll">
                <table className="shipment-table">
                <thead>
                  <tr>
                    <th scope="col">{t('shipments.reference')}</th>
                    <th scope="col">{t('shipments.route')}</th>
                    <th scope="col">{t('shipments.carrier')}</th>
                    <th scope="col">{t('shipments.estimatedArrival')}</th>
                    <th scope="col">{t('col.status')}</th>
                    <th scope="col"><span className="sr-only">{t('common.details')}</span></th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((shipment) => (
                    <tr key={shipment.id} className={selectedId === shipment.id ? 'selected' : ''}>
                      <td>
                        <button className="shipment-reference-button" type="button" onClick={() => { setSelectedId(shipment.id); setEventOpen(false) }}>
                          <strong>{shipment.shipment_reference}</strong>
                          <span>{shipment.tracking_reference}</span>
                        </button>
                      </td>
                      <td><span className="shipment-route-cell">{routeLabel(shipment.origin_location_code, shipment.destination_location_code)}</span></td>
                      <td><span className="shipment-carrier-cell">{shipment.carrier_name}</span><small className="shipment-priority">{transportModeLabel(shipment.transport_mode)}</small></td>
                      <td><strong className="shipment-date">{formatDate(shipment.estimated_arrival_at ?? shipment.planned_arrival_at, locale)}</strong><span className="shipment-date-hint">{shipment.estimated_arrival_at ? t('shipments.estimatedArrival') : t('shipments.arrival')}</span></td>
                      <td><span className="shipment-badges"><StatusBadge status={shipment.status} /><StatusBadge status={shipment.risk_level} /></span></td>
                      <td><button className="shipment-open-button" type="button" onClick={() => { setSelectedId(shipment.id); setEventOpen(false) }} aria-label={`${t('common.viewDetails')}: ${shipment.shipment_reference}`}>→</button></td>
                    </tr>
                  ))}
                </tbody>
                </table>
              </div>
              {isCustomer && customerHasMore && <div className="shipment-pagination">
                <button className="btn btn-secondary" type="button" onClick={() => void loadMoreCustomerShipments()} disabled={loadingCustomerMore}>
                  {loadingCustomerMore ? t('shipments.loadingMore') : t('shipments.loadMore')}
                </button>
                <span>{t('shipments.showingCount')} {formatNumber(customerRows.length, locale)}. {t('shipments.exportScope')}</span>
              </div>}
              {customerMoreError && <p className="shipment-inline-error" role="alert">{customerMoreError}</p>}
            </>
          )}
        </section>

        {selectedId && (
          <aside className="card shipment-detail-card" aria-labelledby="shipment-detail-title">
            {!selected && detail.loading ? (
              <div className="shipment-loading" role="status">{t('common.loading')}</div>
            ) : detail.error ? (
              <div className="alert alert-error" role="alert">{detail.error}</div>
            ) : selected ? (
              <>
                <div className="shipment-detail-head">
                  <div>
                    <p className="shipment-detail-eyebrow">{t('shipments.details')}</p>
                    <h2 id="shipment-detail-title">{selected.shipment.shipment_reference}</h2>
                    <p className="cell-mono">{selected.shipment.tracking_reference}</p>
                  </div>
                  <button className="shipment-close-button" type="button" aria-label={t('common.hideDetails')} onClick={() => setSelectedId(null)}>×</button>
                </div>
                <div className="shipment-detail-route">
                  <span><small>{t('shipments.origin')}</small><strong>{locationNames.get(selected.shipment.origin_location_code) ?? selected.shipment.origin_location_code}</strong><em className="shipment-location-code">{selected.shipment.origin_location_code}</em></span>
                  <i aria-hidden="true" />
                  <span><small>{t('shipments.destination')}</small><strong>{locationNames.get(selected.shipment.destination_location_code) ?? selected.shipment.destination_location_code}</strong><em className="shipment-location-code">{selected.shipment.destination_location_code}</em></span>
                </div>
                <div className="shipment-detail-facts">
                  <div><span>{t('shipments.carrier')}</span><strong>{selected.shipment.carrier_name}</strong></div>
                  <div><span>{t('shipments.transportMode')}</span><strong>{transportModeLabel(selected.shipment.transport_mode)}</strong></div>
                  <div><span>{t('shipments.priority')}</span><strong>{tStatus(selected.shipment.priority, t)}</strong></div>
                  <div><span>{t('shipments.arrival')}</span><strong>{formatDate(selected.shipment.planned_arrival_at, locale)}</strong></div>
                  <div><span>{t('shipments.estimatedArrival')}</span><strong>{selected.shipment.estimated_arrival_at ? formatDate(selected.shipment.estimated_arrival_at, locale) : t('common.none')}</strong><small>{selected.shipment.estimated_arrival_source === 'FEDEX' ? t('shipments.estimatedSourceFedex') : selected.shipment.estimated_arrival_source ? t('shipments.estimatedSourceManual') : ''}</small></div>
                </div>
                <div className="shipment-risk-explanation">
                  <StatusBadge status={selected.shipment.risk_level} />
                  <p>{selected.shipment.risk_reason}</p>
                </div>
                <section className="shipment-documents-panel" aria-labelledby="shipment-documents-title">
                  <div className="shipment-panel-heading">
                    <div><h3 id="shipment-documents-title">{t('shipments.documentsTitle')}</h3><p>{t('shipments.documentsHelp')}</p></div>
                    <span>{documents.data?.length ?? 0}</span>
                  </div>
                  {documents.error && <p className="shipment-inline-error" role="alert">{documents.error}</p>}
                  {documents.loading ? <p className="shipment-panel-empty">{t('common.loading')}</p> : documents.data?.length ? (
                    <ul className="shipment-document-list">
                      {documents.data.map((row) => <li key={row.id}>
                        <div><strong>{row.file_name}</strong><span>{t(`shipments.documentType${row.document_type}`)} · {(row.size_bytes / 1024 / 1024).toFixed(2)} MB</span></div>
                        <button className="btn btn-secondary btn-sm" type="button" onClick={() => void downloadDocument(row)}>{t('shipments.downloadDocument')}</button>
                      </li>)}
                    </ul>
                  ) : <p className="shipment-panel-empty">{t('shipments.noDocuments')}</p>}
                  {canManage && <form className="shipment-document-upload" onSubmit={(event) => void uploadDocument(event)}>
                    <label htmlFor="shipment-document-type">{t('shipments.documentType')}</label>
                    <select id="shipment-document-type" className="input" value={documentType} onChange={(event) => setDocumentType(event.target.value as ShipmentDocument['document_type'])}>
                      <option value="COMMERCIAL_INVOICE">{t('shipments.documentTypeCOMMERCIAL_INVOICE')}</option>
                      <option value="PACKING_LIST">{t('shipments.documentTypePACKING_LIST')}</option>
                      <option value="BILL_OF_LADING">{t('shipments.documentTypeBILL_OF_LADING')}</option>
                      <option value="PROOF_OF_DELIVERY">{t('shipments.documentTypePROOF_OF_DELIVERY')}</option>
                      <option value="OTHER">{t('shipments.documentTypeOTHER')}</option>
                    </select>
                    <label htmlFor="shipment-document-file">{t('shipments.selectPdf')}</label>
                    <input id="shipment-document-file" className="input" type="file" accept="application/pdf,.pdf" onChange={(event) => setDocumentFile(event.target.files?.[0] ?? null)} />
                    <button className="btn btn-secondary btn-sm" type="submit" disabled={uploadingDocument || !documentFile}>
                      {uploadingDocument ? t('common.processing') : t('shipments.uploadDocument')}
                    </button>
                  </form>}
                </section>
                {isCustomer && <form className="shipment-claim-form" onSubmit={(event) => void submitClaim(event)}>
                  <h3>{t('shipments.claimTitle')}</h3>
                  <p>{t('shipments.claimHelp')}</p>
                  <div className="form-field"><label htmlFor="shipment-claim-type">{t('shipments.claimType')}</label>
                    <select id="shipment-claim-type" className="input" value={claimType} onChange={(event) => setClaimType(event.target.value as ShipmentClaim['claim_type'])}>
                      <option value="DAMAGE">{t('shipments.claimTypeDAMAGE')}</option><option value="DELAY">{t('shipments.claimTypeDELAY')}</option><option value="MISSING">{t('shipments.claimTypeMISSING')}</option><option value="DOCUMENT">{t('shipments.claimTypeDOCUMENT')}</option><option value="OTHER">{t('shipments.claimTypeOTHER')}</option>
                    </select>
                  </div>
                  <div className="form-field"><label htmlFor="shipment-claim-description">{t('shipments.claimDescription')}</label><textarea id="shipment-claim-description" className="input" required minLength={10} maxLength={2000} rows={3} value={claimDescription} onChange={(event) => setClaimDescription(event.target.value)} /></div>
                  <button className="btn btn-primary btn-sm" type="submit" disabled={savingClaim}>{savingClaim ? t('common.processing') : t('shipments.submitClaim')}</button>
                </form>}
                {!isCustomer && canSeeWeatherRisk && (
                  <section className="shipment-weather-card" aria-labelledby="shipment-weather-title">
                    <div className="shipment-weather-heading">
                      <h3 id="shipment-weather-title">{t('shipments.weatherTitle')}</h3>
                      <button className="btn btn-secondary btn-sm" type="button" disabled={loadingWeatherRisk} onClick={() => void checkDestinationWeather()}>
                        {loadingWeatherRisk ? t('shipments.weatherLoading') : t('shipments.weatherFetch')}
                      </button>
                    </div>
                    <p className="shipment-weather-help">{t('shipments.weatherHelp')}</p>
                    <p className="shipment-weather-attribution">
                      {t('shipments.weatherAttributionPrefix')}{' '}
                      <a href="https://open-meteo.com/en/license" target="_blank" rel="noreferrer">Open-Meteo</a>{' '}
                      {t('shipments.weatherAttributionSuffix')}
                    </p>
                    {weatherRiskError && <p className="shipment-weather-error" role="alert">{weatherRiskError}</p>}
                    {weatherRisk && (
                      <div className={`shipment-weather-result shipment-weather-${weatherRisk.risk_level.toLowerCase()}`}>
                        <strong>
                          {t('shipments.weatherRiskLevel').replace('{level}', t(
                            weatherRisk.risk_level === 'LOW' ? 'shipments.weatherLow'
                              : weatherRisk.risk_level === 'ELEVATED' ? 'shipments.weatherElevated'
                                : weatherRisk.risk_level === 'SEVERE' ? 'shipments.weatherSevere'
                                  : 'shipments.weatherUnknown',
                          ))}
                        </strong>
                        <span>{weatherRisk.risk_reasons.join(' · ')}</span>
                        <div className="shipment-weather-metrics">
                          <span>{t('shipments.weatherSampledAt')}: {weatherRisk.sampled_at ? formatDate(weatherRisk.sampled_at, locale) : t('common.none')}</span>
                          <span>{t('shipments.weatherPrecipitation')}: {weatherRisk.precipitation_mm === null ? '—' : `${formatNumber(weatherRisk.precipitation_mm, locale)} mm`}</span>
                          <span>{t('shipments.weatherWindGusts')}: {weatherRisk.wind_gusts_kmh === null ? '—' : `${formatNumber(weatherRisk.wind_gusts_kmh, locale)} km/h`}</span>
                        </div>
                        <small>{weatherRisk.scope_note}</small>
                      </div>
                    )}
                  </section>
                )}
                {canManage
                  && selected.shipment.carrier_name.toUpperCase().includes('FEDEX')
                  && integrations.data?.fedex_enabled && (
                    <div className="shipment-carrier-sync">
                      <p>{t('shipments.fedexSyncExplain')}</p>
                      <button className="btn btn-secondary btn-sm" type="button" disabled={syncingCarrier} onClick={() => void syncFedex()}>
                        {syncingCarrier ? t('shipments.syncingCarrier') : t('shipments.syncCarrier')}
                      </button>
                    </div>
                  )}
                {isAdmin && selected && (
                  <form className="shipment-customer-access" onSubmit={saveCustomerAccess}>
                    <h3>{t('shipments.customerAccessTitle')}</h3>
                    <p>{t('shipments.customerAccessHelp')}</p>
                    <div className="form-field">
                      <label htmlFor="shipment-customer-subject">{t('shipments.customerSubject')}</label>
                      <input id="shipment-customer-subject" className="input" maxLength={128} value={customerSubject} onChange={(event) => setCustomerSubject(event.target.value)} placeholder="OIDC sub claim" />
                    </div>
                    <div className="form-field">
                      <label htmlFor="shipment-customer-verification">{t('shipments.verificationNote')}</label>
                      <input id="shipment-customer-verification" className="input" required minLength={4} maxLength={300} value={verificationNote} onChange={(event) => setVerificationNote(event.target.value)} placeholder="Identity verification ticket" />
                    </div>
                    <button className="btn btn-secondary btn-sm" type="submit" disabled={savingCustomerAccess}>
                      {savingCustomerAccess ? t('common.processing') : t('shipments.assignCustomer')}
                    </button>
                  </form>
                )}
                {!isCustomer && <ReeferTelemetryPanel shipmentId={selected.shipment.id} canProvision={isAdmin} />}
                <div className="shipment-timeline-heading">
                  <div><h3>{t('shipments.timeline')}</h3><span>{formatNumber(selected.events.length, locale)} events</span></div>
                  {canManage && <button className="btn btn-secondary btn-sm" type="button" onClick={() => setEventOpen((open) => !open)}>{eventOpen ? t('common.cancel') : t('shipments.addEvent')}</button>}
                </div>

                {eventOpen && canManage && (
                  <form className="shipment-event-form" onSubmit={submitEvent}>
                    <datalist id="shipment-event-location-suggestions">
                      {(locations.data ?? []).map((location) => <option key={location.code} value={location.code}>{location.name}</option>)}
                    </datalist>
                    <div className="form-grid-2">
                      <div className="form-field"><label htmlFor="event-type">{t('shipments.eventType')}</label><select id="event-type" className="input" value={eventForm.event_type} onChange={(event) => setEventForm({ ...eventForm, event_type: event.target.value as typeof eventForm.event_type })}><option value="SHIPMENT">Shipment</option><option value="TRANSPORT">Transport</option><option value="EQUIPMENT">Equipment</option></select></div>
                      <div className="form-field"><label htmlFor="event-classifier">{t('shipments.classifier')}</label><select id="event-classifier" className="input" value={eventForm.event_classifier_code} onChange={(event) => setEventForm({ ...eventForm, event_classifier_code: event.target.value as typeof eventForm.event_classifier_code })}><option value="ACT">ACT · Actual</option><option value="PLN">PLN · Planned</option><option value="EST">EST · Estimated</option></select></div>
                      <div className="form-field"><label htmlFor="event-code">{t('shipments.eventCode')}</label><input id="event-code" className="input shipment-code-input" required minLength={4} maxLength={4} pattern="[A-Za-z0-9]{4}" value={eventForm.event_code} onChange={(event) => setEventForm({ ...eventForm, event_code: event.target.value.toUpperCase() })} /><small>{t('shipments.codeHelp')}</small></div>
                      <div className="form-field"><label htmlFor="event-milestone">{t('shipments.milestone')}</label><select id="event-milestone" className="input" value={eventForm.milestone} onChange={(event) => setEventForm({ ...eventForm, milestone: event.target.value as ShipmentMilestone })}>{(['BOOKED', 'PICKED_UP', 'DEPARTED', 'ARRIVED', 'DELIVERED', 'EXCEPTION', 'CUSTOMS_HOLD', 'CANCELLED', 'OTHER'] as ShipmentMilestone[]).map((milestone) => <option key={milestone} value={milestone}>{tStatus(milestone, t)}</option>)}</select></div>
                      <div className="form-field"><label htmlFor="event-time">{t('shipments.eventTime')}</label><input id="event-time" className="input" type="datetime-local" required value={eventForm.event_datetime} onChange={(event) => setEventForm({ ...eventForm, event_datetime: event.target.value })} /></div>
                      <div className="form-field"><label htmlFor="event-location">{t('shipments.eventLocation')}</label><input id="event-location" className="input shipment-code-input" minLength={5} maxLength={5} list="shipment-event-location-suggestions" value={eventForm.event_location_code} onFocus={() => setLocationSearch(eventForm.event_location_code)} onChange={(event) => { setEventForm({ ...eventForm, event_location_code: event.target.value.toUpperCase() }); setLocationSearch(event.target.value) }} /></div>
                      <div className="form-field shipment-event-description"><label htmlFor="event-description">{t('shipments.description')}</label><input id="event-description" className="input" required minLength={2} maxLength={500} value={eventForm.description} onChange={(event) => setEventForm({ ...eventForm, description: event.target.value })} /></div>
                      <div className="form-field"><label htmlFor="event-provider-id">{t('shipments.providerEventId')}</label><input id="event-provider-id" className="input" maxLength={128} value={eventForm.provider_event_id} onChange={(event) => setEventForm({ ...eventForm, provider_event_id: event.target.value })} /></div>
                    </div>
                    <button className="btn btn-primary" type="submit" disabled={savingEvent}>{savingEvent ? t('common.processing') : t('shipments.addEvent')}</button>
                  </form>
                )}

                {selected.events.length === 0 ? (
                  <p className="shipment-no-events">{t('shipments.noEvents')}</p>
                ) : (
                  <ol className="shipment-timeline">
                    {selected.events.map((shipmentEvent) => (
                      <li key={shipmentEvent.id} className={`shipment-timeline-event shipment-event-${shipmentEvent.milestone.toLowerCase()}`}>
                        <span className="shipment-timeline-node" aria-hidden="true" />
                        <div className="shipment-event-copy">
                          <div className="shipment-event-meta"><strong>{tStatus(shipmentEvent.milestone, t)}</strong><span>{shipmentEvent.event_classifier_code} · {shipmentEvent.event_type}</span></div>
                          <p>{shipmentEvent.description}</p>
                          <div className="shipment-event-foot"><span className="cell-mono">{shipmentEvent.event_code}{shipmentEvent.event_location_code ? ` · ${locationLabel(shipmentEvent.event_location_code)}` : ''}</span><time dateTime={shipmentEvent.event_datetime}>{formatDate(shipmentEvent.event_datetime, locale)}</time></div>
                          {!isCustomer && isStaffShipmentEvent(shipmentEvent) && (
                            <small>Source: {shipmentEvent.source_provider === 'MANUAL' ? 'Operations entry' : shipmentEvent.source_provider} · {shipmentEvent.created_by}</small>
                          )}
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
              </>
            ) : null}
          </aside>
        )}
      </div>
      {(isCustomer || canManage) && <section className="card shipment-claims-panel" aria-labelledby="shipment-claims-title">
        <div className="shipment-panel-heading"><div><span className="shipment-detail-eyebrow">{t('shipments.claimEyebrow')}</span><h2 id="shipment-claims-title">{t('shipments.claimsTitle')}</h2><p>{t('shipments.claimsHelp')}</p></div><span>{claims.data?.length ?? 0}</span></div>
        {claims.error && <div className="alert alert-error" role="alert">{claims.error}</div>}
        {claims.loading ? <p className="shipment-panel-empty">{t('common.loading')}</p> : claims.data?.length ? <div className="shipment-claims-list">
          {claims.data.map((claim) => <article key={claim.id} className="shipment-claim-row">
            <div className="shipment-claim-row-main"><div><button className="shipment-claim-reference" type="button" onClick={() => setSelectedId(claim.shipment_id)}>{claim.shipment_reference}</button><span>{t(`shipments.claimType${claim.claim_type}`)} · {formatDate(claim.created_at, locale)}</span></div><StatusBadge status={claim.status} /></div>
            <p>{claim.description}</p>
            {claim.resolution_note && <small>{t('shipments.resolutionNote')}: {claim.resolution_note}</small>}
            {canManage && <div className="shipment-claim-review">
              <label><span>{t('shipments.resolutionNote')}</span><input className="input" maxLength={2000} value={resolutionNotes[claim.id] ?? claim.resolution_note ?? ''} onChange={(event) => setResolutionNotes((previous) => ({ ...previous, [claim.id]: event.target.value }))} placeholder={t('shipments.resolutionPlaceholder')} /></label>
              <label><span>{t('shipments.updateClaimStatus')}</span><select className="input" value={claim.status} disabled={claimActionId === claim.id} onChange={(event) => void changeClaimStatus(claim, event.target.value as ShipmentClaim['status'])}>
                {[claim.status, ...claimNextStatuses[claim.status]].map((status) => <option key={status} value={status}>{t(`status.${status}`)}</option>)}
              </select></label>
            </div>}
          </article>)}
        </div> : <p className="shipment-panel-empty">{t('shipments.noClaims')}</p>}
      </section>}
    </div>
  )
}
