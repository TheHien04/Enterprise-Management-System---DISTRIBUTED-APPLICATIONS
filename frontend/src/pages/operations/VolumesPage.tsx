import { FormEvent, useMemo, useState } from 'react'
import { operationsApi } from '@/api/modules'
import { useAsync } from '@/hooks/useAsync'
import useServiceCatalog from '@/hooks/useServiceCatalog'
import { useToast } from '@/context/ToastContext'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { PageCreateToggle, PageHeader, StatusBadge, StatCard, TableSkeleton } from '@/components/ui'
import DataTable, { type DataTableColumn } from '@/components/ui/DataTable'
import ServiceLabel from '@/components/logistics/ServiceLabel'
import { Icons } from '@/components/ui/icons'
import { formatNumber, formatPeriod, formatShortDate } from '@/i18n/helpers'
import { interpolate } from '@/i18n/messages'
import {
  filterVolumes,
  summarizeRouteLanes,
  countVolumeRecordsByPeriod,
  volumesToCsv,
} from '@/lib/operationsInsights'
import type { LogisticsLocation, Period, Volume } from '@/types/domain'
import './OperationsInsights.css'

function currentPeriod(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

export default function VolumesPage() {
  const { hasRole } = useAuth()
  const canManageOperations = hasRole('OPERATIONS', 'ADMIN')
  const { showToast } = useToast()
  const { t, locale } = useLocale()
  const { services, byCode: serviceByCode } = useServiceCatalog()
  const [locationQuery, setLocationQuery] = useState('')
  const [draftFilters, setDraftFilters] = useState({
    contractCode: '',
    period: '',
    serviceCode: 'ALL',
  })
  const [activeFilters, setActiveFilters] = useState(draftFilters)
  const periods = useAsync(async () => (await operationsApi.listPeriods()).data, [])
  const volumes = useAsync(async () => (await operationsApi.listVolumes()).data, [])
  const locationReferenceCodes = useMemo(
    () => [...new Set((volumes.data ?? []).flatMap((volume) => [
      volume.location_code,
      volume.origin_location_code,
      volume.destination_location_code,
    ]).filter((code): code is string => Boolean(code)))].sort(),
    [volumes.data],
  )
  const locationReferences = useAsync(
    async () => locationReferenceCodes.length
      ? (await operationsApi.listLocationsByCodes(locationReferenceCodes)).data
      : [],
    [locationReferenceCodes.join(',')],
  )
  const locations = useAsync(
    async () => (await operationsApi.listLocations({
      country_code: 'VN',
      q: locationQuery.trim().length >= 2 ? locationQuery.trim() : undefined,
      limit: 100,
    })).data,
    [locationQuery],
  )
  const [periodStatusFilter, setPeriodStatusFilter] = useState<'ALL' | 'OPEN' | 'LOCKED'>('ALL')
  const [periodInput, setPeriodInput] = useState(currentPeriod)
  const [periodComposerOpen, setPeriodComposerOpen] = useState(false)
  const [volumeComposerOpen, setVolumeComposerOpen] = useState(false)
  const [creatingPeriod, setCreatingPeriod] = useState(false)
  const [lockingPeriod, setLockingPeriod] = useState<string | null>(null)
  const [volumeForm, setVolumeForm] = useState({
    contract_code: 'HD2026001',
    service_code: 'DV001',
    quantity: 100,
    record_date: `${currentPeriod()}-15`,
    period: currentPeriod(),
    location_code: 'VNSGN',
    origin_location_code: '',
    destination_location_code: '',
  })
  const [savingVolume, setSavingVolume] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editQty, setEditQty] = useState(0)
  const [savingEdit, setSavingEdit] = useState(false)

  const periodStatus = (period: string) =>
    periods.data?.find((p) => p.period === period)?.status ?? 'OPEN'

  const filteredPeriods = useMemo(() => {
    const rows = periods.data ?? []
    if (periodStatusFilter === 'ALL') return rows
    return rows.filter((p) => p.status === periodStatusFilter)
  }, [periods.data, periodStatusFilter])

  const visibleVolumes = useMemo(
    () => filterVolumes(volumes.data ?? [], activeFilters),
    [volumes.data, activeFilters],
  )

  const recordsByPeriod = useMemo(() => {
    const map: Record<string, number> = {}
    for (const v of volumes.data ?? []) {
      map[v.period] = (map[v.period] ?? 0) + 1
    }
    return map
  }, [volumes.data])

  const locationByCode = useMemo(
    () => new Map([...(locations.data ?? []), ...(locationReferences.data ?? [])].map((location) => [location.code, location])),
    [locations.data, locationReferences.data],
  )

  function locationLabel(code: string | null | undefined) {
    if (!code) return '—'
    const location = locationByCode.get(code)
    return location ? `${location.name} (${location.code})` : code
  }

  function locationName(code: string) {
    return locationByCode.get(code)?.name ?? code
  }

  const volumeTrend = useMemo(() => countVolumeRecordsByPeriod(visibleVolumes), [visibleVolumes])
  const routeLanes = useMemo(() => summarizeRouteLanes(visibleVolumes), [visibleVolumes])
  const maxTrendRecords = Math.max(1, ...volumeTrend.map((point) => point.records))
  const serviceOptions = [...new Set([
    ...services.map((service) => service.code),
    ...(volumes.data ?? []).map((volume) => volume.service_code),
  ])].sort()

  function serviceOptionLabel(code: string) {
    const service = serviceByCode.get(code)
    return service ? `${service.name} · per ${service.unit.toLowerCase()} (${code})` : code
  }

  function quantityLabel(quantity: number, code: string) {
    const unit = serviceByCode.get(code)?.unit.toLowerCase()
    if (!unit) return `${formatNumber(quantity, locale)} ${t('ops.units')}`
    const pluralUnit = quantity === 1 ? unit : unit.endsWith('y') ? `${unit.slice(0, -1)}ies` : `${unit}s`
    return `${formatNumber(quantity, locale)} ${pluralUnit}`
  }

  function unitLabel(code: string) {
    const unit = serviceByCode.get(code)?.unit.toLowerCase()
    if (!unit) return t('ops.units')
    return unit.endsWith('y') ? `${unit.slice(0, -1)}ies` : `${unit}s`
  }

  function exportVisibleVolumes() {
    if (visibleVolumes.length === 0) return
    const locationNames = new Map([...locationByCode].map(([code, location]) => [code, location.name]))
    const blob = new Blob([`\uFEFF${volumesToCsv(visibleVolumes, serviceByCode, locationNames)}`], {
      type: 'text/csv;charset=utf-8',
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `operations-volumes-${new Date().toISOString().slice(0, 10)}.csv`
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 0)
  }

  function applyVolumeFilters(event: FormEvent) {
    event.preventDefault()
    setActiveFilters({ ...draftFilters, contractCode: draftFilters.contractCode.trim() })
  }

  function clearVolumeFilters() {
    const cleared = { contractCode: '', period: '', serviceCode: 'ALL' }
    setDraftFilters(cleared)
    setActiveFilters(cleared)
  }

  async function onCreatePeriod(event: FormEvent) {
    event.preventDefault()
    setCreatingPeriod(true)
    try {
      await operationsApi.createPeriod(periodInput)
      showToast('success', t('toast.periodCreated'), periodInput)
      setVolumeForm((prev) => ({
        ...prev,
        period: periodInput,
        record_date: `${periodInput}-15`,
      }))
      setPeriodComposerOpen(false)
      setVolumeComposerOpen(true)
      await periods.reload()
    } catch (err) {
      const message = err instanceof Error ? err.message : t('error.unknown')
      const alreadyExists =
        /already exists/i.test(message) || (periods.data ?? []).some((p) => p.period === periodInput)
      if (alreadyExists) {
        showToast('info', t('toast.periodExists'), interpolate(t('toast.periodExistsDesc'), { period: periodInput }))
        setVolumeForm((prev) => ({
          ...prev,
          period: periodInput,
          record_date: `${periodInput}-15`,
        }))
        setPeriodComposerOpen(false)
        setVolumeComposerOpen(true)
        await periods.reload()
      } else {
        showToast('error', t('toast.createFailed'), message)
      }
    } finally {
      setCreatingPeriod(false)
    }
  }

  async function lockPeriodRow(period: string) {
    setLockingPeriod(period)
    try {
      await operationsApi.lockPeriod(period)
      showToast('success', t('toast.periodLocked'), period)
      await periods.reload()
    } catch (err) {
      showToast('error', t('toast.lockFailed'), err instanceof Error ? err.message : t('error.unknown'))
    } finally {
      setLockingPeriod(null)
    }
  }

  async function onCreateVolume(event: FormEvent) {
    event.preventDefault()
    setSavingVolume(true)
    try {
      const payload = volumeForm.service_code === 'DV004'
        ? { ...volumeForm, location_code: null }
        : { ...volumeForm, origin_location_code: null, destination_location_code: null }
      await operationsApi.createVolume(payload)
      showToast('success', t('toast.volumeRecorded'), `${serviceByCode.get(volumeForm.service_code)?.name ?? volumeForm.service_code} · ${quantityLabel(volumeForm.quantity, volumeForm.service_code)}`)
      await volumes.reload()
    } catch (err) {
      showToast('error', t('toast.createFailed'), err instanceof Error ? err.message : t('error.unknown'))
    } finally {
      setSavingVolume(false)
    }
  }

  function startEdit(row: Volume) {
    if (periodStatus(row.period) === 'LOCKED') {
      showToast('error', t('toast.periodLocked'), t('ops.cannotEditLocked'))
      return
    }
    setEditingId(row.id)
    setEditQty(row.quantity)
  }

  async function saveEdit(row: Volume) {
    setSavingEdit(true)
    try {
      await operationsApi.updateVolume(row.id, editQty)
      showToast('success', t('toast.volumeUpdated'), `${row.service_code} → ${editQty}`)
      setEditingId(null)
      await volumes.reload()
    } catch (err) {
      showToast('error', t('toast.updateFailed'), err instanceof Error ? err.message : t('error.unknown'))
    } finally {
      setSavingEdit(false)
    }
  }

  const periodColumns: DataTableColumn<Period>[] = [
    { key: 'period', header: t('col.period'), sortable: true, sortValue: (r) => r.period, render: (r) => formatPeriod(r.period) },
    { key: 'status', header: t('col.status'), render: (r) => <StatusBadge status={r.status} /> },
    {
      key: 'qty',
      header: t('ops.periodRecords'),
      render: (r) => formatNumber(recordsByPeriod[r.period] ?? 0, locale),
    },
    {
      key: 'actions',
      header: t('col.actions'),
      render: (r) =>
        canManageOperations && r.status !== 'LOCKED' ? (
          <button className="btn btn-secondary btn-sm" disabled={lockingPeriod === r.period} onClick={() => lockPeriodRow(r.period)}>
            {lockingPeriod === r.period ? '…' : t('common.lock')}
          </button>
        ) : null,
    },
  ]

  const volumeColumns: DataTableColumn<Volume>[] = [
    { key: 'contract', header: t('col.contract'), render: (r) => <span className="cell-mono">{r.contract_code}</span> },
    { key: 'service', header: t('col.service'), render: (r) => <ServiceLabel code={r.service_code} services={serviceByCode} /> },
    {
      key: 'location',
      header: t('ops.locationOrRoute'),
      render: (r) => r.origin_location_code && r.destination_location_code
        ? `${locationLabel(r.origin_location_code)} → ${locationLabel(r.destination_location_code)}`
        : locationLabel(r.location_code),
    },
    {
      key: 'qty',
      header: t('col.quantity'),
      sortable: true,
      sortValue: (r) => r.quantity,
      render: (r) =>
        editingId === r.id ? (
          <input
            className="input"
            style={{ width: 100 }}
            type="number"
            min={0.01}
            step="any"
            value={editQty}
            onChange={(e) => setEditQty(Number(e.target.value))}
          />
        ) : (
          quantityLabel(r.quantity, r.service_code)
        ),
    },
    { key: 'date', header: t('col.date'), render: (r) => formatShortDate(r.record_date) },
    { key: 'period', header: t('col.period'), sortable: true, sortValue: (r) => r.period, render: (r) => formatPeriod(r.period) },
    {
      key: 'lock',
      header: t('col.status'),
      render: (r) => <StatusBadge status={periodStatus(r.period)} />,
    },
    {
      key: 'actions',
      header: t('col.actions'),
      render: (r) => {
        const locked = periodStatus(r.period) === 'LOCKED'
        if (!canManageOperations) return null
        if (editingId === r.id) {
          return (
            <div className="cell-actions">
              <button className="btn btn-sm" disabled={savingEdit} onClick={() => saveEdit(r)}>
                {savingEdit ? '…' : t('common.save')}
              </button>
              <button className="btn btn-secondary btn-sm" onClick={() => setEditingId(null)}>
                {t('common.cancel')}
              </button>
            </div>
          )
        }
        return (
          <button className="btn btn-secondary btn-sm" disabled={locked} onClick={() => startEdit(r)}>
            {t('common.edit')}
          </button>
        )
      },
    },
  ]

  const openCount = (periods.data ?? []).filter((p) => p.status === 'OPEN').length
  const lockedCount = (periods.data ?? []).filter((p) => p.status === 'LOCKED').length

  return (
    <div className="page-enter">
      <PageHeader
        eyebrow={t('uc.volumeTracking')}
        title={t('page.operations.title')}
        subtitle={t('page.operations.subtitle')}
        actions={canManageOperations && (
          <>
            <PageCreateToggle
              open={periodComposerOpen}
              panelId="period-create-form"
              openLabel={t('ops.createPeriodAction')}
              closeLabel={t('common.cancel')}
              onToggle={() => setPeriodComposerOpen((open) => !open)}
            />
            <PageCreateToggle
              open={volumeComposerOpen}
              panelId="volume-create-form"
              openLabel={t('ops.recordTitle')}
              closeLabel={t('common.cancel')}
              onToggle={() => setVolumeComposerOpen((open) => !open)}
            />
          </>
        )}
      />

      <aside className="operations-data-note" aria-label={t('ops.dataHelpTitle')}>
        <strong>{t('ops.dataHelpTitle')}</strong>
        <p>{t('ops.dataHelpDescription')}</p>
        <span>{t('ops.dataHelpExample')}</span>
      </aside>

      <div className="grid-stats" style={{ marginBottom: 20 }}>
        <StatCard
          label={t('ops.activityRecords')}
          value={formatNumber(visibleVolumes.length, locale)}
          trend={t('ops.activityRecordsTrend')}
          icon={Icons.operations}
        />
        <StatCard
          label={t('status.OPEN')}
          value={openCount}
          trend={t('ops.openPeriodsTrend')}
          icon={Icons.operations}
        />
        <StatCard
          label={t('status.LOCKED')}
          value={lockedCount}
          trend={t('ops.lockedPeriodsTrend')}
          icon={Icons.operations}
        />
      </div>

      <div className="operations-insights-grid">
        <section className="card operations-insight-card" aria-labelledby="volume-trend-title">
          <div className="card-header">
            <div>
              <h3 className="card-title" id="volume-trend-title">{t('ops.recordsByMonth')}</h3>
              <p className="card-subtitle">{t('ops.recordsByMonthHelp')}</p>
            </div>
            <span className="operations-insight-count">{visibleVolumes.length} {t('ops.records')}</span>
          </div>
          {volumeTrend.length === 0 ? (
            <p className="operations-insight-empty">{t('ops.noMonthlyRecords')}</p>
          ) : (
            <ul className="volume-trend-list">
              {volumeTrend.map((point) => (
                <li className="volume-trend-row" key={point.period}>
                  <span className="volume-trend-period">{formatPeriod(point.period)}</span>
                  <span className="volume-trend-track" aria-hidden="true">
                    <span
                      className="volume-trend-bar"
                      style={{ width: `${Math.max(4, (point.records / maxTrendRecords) * 100)}%` }}
                    />
                  </span>
                  <strong className="volume-trend-value">{formatNumber(point.records, locale)}</strong>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card operations-insight-card" aria-labelledby="route-lanes-title">
          <div className="card-header">
            <div>
              <h3 className="card-title" id="route-lanes-title">{t('ops.transportRoutes')}</h3>
              <p className="card-subtitle">{t('ops.transportRoutesHelp')}</p>
            </div>
            <span className="operations-insight-count">{routeLanes.length} lanes</span>
          </div>
          {routeLanes.length === 0 ? (
            <p className="operations-insight-empty">No route-based records match these filters.</p>
          ) : (
            <ol className="route-lane-list">
              {routeLanes.map((lane) => (
                <li className="route-lane-row" key={`${lane.origin}-${lane.destination}`}>
                  <div className="route-lane-points">
                    <span className="route-lane-point">
                      <strong>{locationName(lane.origin)}</strong>
                      <small>{lane.origin}</small>
                    </span>
                    <span className="route-lane-connector" aria-hidden="true"><span /></span>
                    <span className="route-lane-point route-lane-destination">
                      <strong>{locationName(lane.destination)}</strong>
                      <small>{lane.destination}</small>
                    </span>
                  </div>
                  <div className="route-lane-total">
                    <strong>{formatNumber(lane.quantity, locale)}</strong>
                    <span>{quantityLabel(lane.quantity, 'DV004')} · {lane.records} {t('ops.records').toLowerCase()}</span>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">{t('ops.periodsTitle')}</h3>
            <p className="card-subtitle">{t('ops.periodsSubtitle')}</p>
          </div>
        </div>
        {canManageOperations && <form id="period-create-form" hidden={!periodComposerOpen} className="form-grid create-record-form create-record-form-inline ops-period-create-form" onSubmit={onCreatePeriod}>
          <div className="form-field">
            <label htmlFor="period">{t('ops.billingMonth')}</label>
            <input id="period" className="input" placeholder="2026-08" pattern="\d{4}-\d{2}" value={periodInput} onChange={(e) => setPeriodInput(e.target.value)} required />
            <small className="form-hint">{t('ops.billingMonthFormat')}</small>
          </div>
          <div>
            <button className="btn" type="submit" disabled={creatingPeriod}>{creatingPeriod ? '…' : t('common.create')}</button>
          </div>
        </form>}

        <div className="pipeline-strip" role="group" aria-label={t('ops.periodFilter')}>
          {(['ALL', 'OPEN', 'LOCKED'] as const).map((key) => (
            <button
              key={key}
              type="button"
              className={`pipeline-chip${periodStatusFilter === key ? ' active' : ''}`}
              onClick={() => setPeriodStatusFilter(key)}
            >
              {key === 'ALL' ? t('pipeline.all') : t(`status.${key}` as 'status.OPEN')}
              <span className="pipeline-count">
                {key === 'ALL'
                  ? periods.data?.length ?? 0
                  : key === 'OPEN'
                    ? openCount
                    : lockedCount}
              </span>
            </button>
          ))}
        </div>

        {periods.loading ? (
          <TableSkeleton rows={3} />
        ) : periods.error ? (
          <div className="alert alert-error" role="alert">{periods.error}</div>
        ) : (
          <DataTable
            columns={periodColumns}
            data={filteredPeriods}
            rowKey={(r) => r.id}
            searchKeys={(r) => `${r.period} ${r.status}`}
            searchPlaceholder={t('search.periods')}
            emptyTitle={t('ops.noPeriods')}
            emptyDescription={t('ops.noPeriodsDesc')}
            rowClassName={(r) => (r.status === 'LOCKED' ? 'row-locked' : undefined)}
          />
        )}
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-header">
          <div>
            <h3 className="card-title">{t('ops.recordTitle')}</h3>
            <p className="card-subtitle">{t('ops.recordSubtitle')}</p>
          </div>
        </div>
        {canManageOperations && <form id="volume-create-form" hidden={!volumeComposerOpen} className="form-grid create-record-form create-record-form-inline ops-volume-create-form" onSubmit={onCreateVolume}>
          <div className="form-field">
            <label htmlFor="location-search">Find a logistics location</label>
            <input
              id="location-search"
              className="input"
              value={locationQuery}
              onChange={(e) => setLocationQuery(e.target.value)}
              placeholder="Search by location code or name"
              autoComplete="off"
            />
            {locations.error && <p className="alert alert-error" role="alert">{locations.error}</p>}
          </div>
          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="vol-contract">{t('col.contract')}</label>
              <input id="vol-contract" className="input" value={volumeForm.contract_code} onChange={(e) => setVolumeForm({ ...volumeForm, contract_code: e.target.value })} required />
            </div>
            <div className="form-field">
              <label htmlFor="vol-service">{t('col.service')}</label>
              <select id="vol-service" className="input" value={volumeForm.service_code} onChange={(e) => setVolumeForm({ ...volumeForm, service_code: e.target.value })} required>
                {serviceOptions.map((code) => <option key={code} value={code}>{serviceOptionLabel(code)}</option>)}
              </select>
            </div>
          </div>
          {volumeForm.service_code === 'DV004' ? (
            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="vol-origin">Origin location</label>
                <select id="vol-origin" className="input" value={volumeForm.origin_location_code} onChange={(e) => setVolumeForm({ ...volumeForm, origin_location_code: e.target.value })} required>
                  <option value="">Select an approved location</option>
                  {(locations.data ?? []).map((location: LogisticsLocation) => <option key={location.code} value={location.code}>{location.name} ({location.code})</option>)}
                </select>
              </div>
              <div className="form-field">
                <label htmlFor="vol-destination">Destination location</label>
                <select id="vol-destination" className="input" value={volumeForm.destination_location_code} onChange={(e) => setVolumeForm({ ...volumeForm, destination_location_code: e.target.value })} required>
                  <option value="">Select an approved location</option>
                  {(locations.data ?? []).map((location: LogisticsLocation) => <option key={location.code} value={location.code}>{location.name} ({location.code})</option>)}
                </select>
              </div>
            </div>
          ) : (
            <div className="form-field">
              <label htmlFor="vol-location">Service location</label>
              <select id="vol-location" className="input" value={volumeForm.location_code} onChange={(e) => setVolumeForm({ ...volumeForm, location_code: e.target.value })} required>
                <option value="">Select an approved location</option>
                {(locations.data ?? []).map((location: LogisticsLocation) => <option key={location.code} value={location.code}>{location.name} ({location.code})</option>)}
              </select>
            </div>
          )}
          <div className="form-grid-2">
            <div className="form-field">
              <label htmlFor="vol-qty">{interpolate(t('ops.quantityForUnit'), { unit: unitLabel(volumeForm.service_code) })}</label>
              <input id="vol-qty" className="input" type="number" min={0.01} step="any" value={volumeForm.quantity} onChange={(e) => setVolumeForm({ ...volumeForm, quantity: Number(e.target.value) })} required />
            </div>
            <div className="form-field">
              <label htmlFor="vol-period">{t('ops.billingMonth')}</label>
              <input id="vol-period" className="input" pattern="\d{4}-\d{2}" value={volumeForm.period} onChange={(e) => setVolumeForm({ ...volumeForm, period: e.target.value })} required />
              <small className="form-hint">{t('ops.billingMonthFormat')}</small>
            </div>
          </div>
          <div className="form-field">
            <label htmlFor="vol-date">{t('col.date')}</label>
            <input id="vol-date" className="input" type="date" value={volumeForm.record_date} onChange={(e) => setVolumeForm({ ...volumeForm, record_date: e.target.value })} required />
          </div>
          <div>
            <button className="btn" type="submit" disabled={savingVolume}>{savingVolume ? '…' : t('common.save')}</button>
          </div>
        </form>}
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">{t('ops.recordsTitle')}</h3>
            <p className="card-subtitle">
              {visibleVolumes.length} {t('ops.entries')} — {t('ops.editHint')}
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={exportVisibleVolumes}
            disabled={visibleVolumes.length === 0}
          >
            {Icons.download}
            Export CSV
          </button>
        </div>
        <form className="operations-filter-bar" onSubmit={applyVolumeFilters}>
          <div className="form-field">
            <label htmlFor="filter-contract">Contract</label>
            <input
              id="filter-contract"
              className="input"
              value={draftFilters.contractCode}
              onChange={(event) => setDraftFilters({ ...draftFilters, contractCode: event.target.value })}
              placeholder="All contracts"
            />
          </div>
          <div className="form-field">
            <label htmlFor="filter-period">Period</label>
            <select
              id="filter-period"
              className="input"
              value={draftFilters.period}
              onChange={(event) => setDraftFilters({ ...draftFilters, period: event.target.value })}
            >
              <option value="">{t('ops.allMonths')}</option>
              {[...(periods.data ?? [])].sort((a, b) => b.period.localeCompare(a.period)).map((period) => (
                <option key={period.id} value={period.period}>{formatPeriod(period.period)}</option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="filter-service">Service</label>
            <select
              id="filter-service"
              className="input"
              value={draftFilters.serviceCode}
              onChange={(event) => setDraftFilters({ ...draftFilters, serviceCode: event.target.value })}
            >
              <option value="ALL">All services</option>
              {serviceOptions.map((service) => <option key={service} value={service}>{serviceOptionLabel(service)}</option>)}
            </select>
          </div>
          <div className="operations-filter-actions">
            <button className="btn btn-sm" type="submit">Apply filters</button>
            <button className="btn btn-secondary btn-sm" type="button" onClick={clearVolumeFilters}>Clear</button>
          </div>
        </form>
        <p className="operations-filter-status" aria-live="polite">
          Showing {visibleVolumes.length} of {volumes.data?.length ?? 0} operation records
        </p>
        {volumes.error && <div className="alert alert-error" role="alert">{volumes.error}</div>}
        {volumes.loading ? (
          <TableSkeleton rows={4} />
        ) : (
          <DataTable
            columns={volumeColumns}
            data={visibleVolumes}
            rowKey={(r) => r.id}
            searchKeys={(r) => `${r.contract_code} ${r.service_code} ${r.period} ${r.origin_location_code ?? ''} ${r.destination_location_code ?? ''} ${r.location_code ?? ''}`}
            searchPlaceholder={t('search.volumes')}
            emptyTitle={t('ops.noVolumes')}
            emptyDescription={t('ops.noVolumesDesc')}
            rowClassName={(r) => (periodStatus(r.period) === 'LOCKED' ? 'row-locked' : undefined)}
          />
        )}
      </div>
    </div>
  )
}
