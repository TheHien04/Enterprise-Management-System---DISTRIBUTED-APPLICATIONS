import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { billingApi, contractsApi, operationsApi } from '@/api/modules'
import { useAsync } from '@/hooks/useAsync'
import { useToast } from '@/context/ToastContext'
import { useAuth } from '@/context/AuthContext'
import { useLocale } from '@/context/LocaleContext'
import { PageCreateToggle, PageHeader, StatusBadge, TableSkeleton } from '@/components/ui'
import DataTable, { type DataTableColumn } from '@/components/ui/DataTable'
import { Icons } from '@/components/ui/icons'
import { formatNumber, formatPeriod } from '@/i18n/helpers'
import { interpolate } from '@/i18n/messages'
import { isDemoMode } from '@/config/runtimeConfig'
import type { BillingSheet, Contract, Period } from '@/types/domain'

export default function BillingPage() {
  const { hasRole } = useAuth()
  const canManageBilling = hasRole('ACCOUNTING', 'ADMIN')
  const canGenerateBilling = canManageBilling && isDemoMode
  const { showToast } = useToast()
  const { t, locale } = useLocale()
  const sheets = useAsync(async () => (await billingApi.list()).data, [])
  const contracts = useAsync(
    async () => canGenerateBilling ? (await contractsApi.list()).data : [],
    [canGenerateBilling],
  )
  const periods = useAsync(
    async () => canGenerateBilling ? (await operationsApi.listPeriods()).data : [],
    [canGenerateBilling],
  )
  const [generating, setGenerating] = useState(false)
  const [generatorOpen, setGeneratorOpen] = useState(false)
  const [contractCode, setContractCode] = useState('')
  const [period, setPeriod] = useState('')
  const [actionLoading, setActionLoading] = useState<string | null>(null)

  const eligibleContracts = useMemo(
    () => (contracts.data ?? []).filter((contract: Contract) => ['ACTIVE', 'APPROVED'].includes(contract.status)),
    [contracts.data],
  )
  const billablePeriods = useMemo(
    () => (periods.data ?? []).filter((item: Period) => ['LOCKED', 'RECONCILED'].includes(item.status)),
    [periods.data],
  )
  const availablePeriods = useMemo(
    () => billablePeriods.filter((item) => !(sheets.data ?? []).some(
      (sheet) => sheet.contract_code === contractCode && sheet.period === item.period,
    )),
    [billablePeriods, sheets.data, contractCode],
  )

  useEffect(() => {
    if (!eligibleContracts.some((contract) => contract.code === contractCode)) {
      setContractCode(eligibleContracts[0]?.code ?? '')
    }
  }, [contractCode, eligibleContracts])

  useEffect(() => {
    if (!availablePeriods.some((item) => item.period === period)) {
      setPeriod(availablePeriods[0]?.period ?? '')
    }
  }, [availablePeriods, period])

  async function generateSelected(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!contractCode || !period) return
    setGenerating(true)
    try {
      await billingApi.generate(contractCode, period)
      showToast('success', t('toast.billingGenerated'), `${contractCode} / ${formatPeriod(period)}`)
      setGeneratorOpen(false)
      await sheets.reload()
    } catch (err) {
      showToast('error', t('toast.generateFailed'), err instanceof Error ? err.message : t('error.unknown'))
    } finally {
      setGenerating(false)
    }
  }

  async function runAction(sheetId: string, action: 'reconcile' | 'submit' | 'sendEsign' | 'completeEsign' | 'publish') {
    const key = `${action}-${sheetId}`
    setActionLoading(key)
    try {
      const fn = {
        reconcile: billingApi.reconcile,
        submit: billingApi.submit,
        sendEsign: billingApi.sendEsign,
        completeEsign: billingApi.completeEsign,
        publish: billingApi.publish,
      }[action]
      await fn(sheetId)
      showToast('success', interpolate(t('toast.actionCompleted'), { action }), sheetId.slice(0, 8))
      await sheets.reload()
    } catch (err) {
      showToast('error', interpolate(t('toast.actionFailed'), { action }), err instanceof Error ? err.message : t('error.unknown'))
    } finally {
      setActionLoading(null)
    }
  }

  function renderActions(sheet: BillingSheet) {
    const busy = (a: string) => actionLoading === `${a}-${sheet.id}`
    const showReconcile = canManageBilling && ['CALCULATED', 'REVISION_REQUESTED'].includes(sheet.approval_status)
    const showSubmit = canManageBilling && sheet.approval_status === 'RECONCILED'
    const showSendEsign = canManageBilling
      && sheet.approval_status === 'APPROVED'
      && ['NONE', 'FAILED', 'CANCELLED'].includes(sheet.signing_status)
    const showCompleteDemoSign = canManageBilling && isDemoMode && sheet.signing_status === 'SIGNING'
    const showPublish = canManageBilling && sheet.signing_status === 'SIGNED' && sheet.issuance_status !== 'ISSUED'
    return (
      <div className="cell-actions">
        <Link to={`/billing/${sheet.id}`} className="btn btn-secondary btn-sm">
          {t('billing.openWizard')} {Icons.external}
        </Link>
        {showReconcile && <button className="btn btn-sm" disabled={busy('reconcile')} onClick={() => runAction(sheet.id, 'reconcile')}>
          {busy('reconcile') ? '…' : t('common.reconcile')}
        </button>}
        {showSubmit && <button className="btn btn-sm" disabled={busy('submit')} onClick={() => runAction(sheet.id, 'submit')}>
          {busy('submit') ? '…' : t('common.submit')}
        </button>}
        {showSendEsign && <button className="btn btn-sm" disabled={busy('sendEsign')} onClick={() => runAction(sheet.id, 'sendEsign')}>
          {busy('sendEsign') ? '…' : t('common.esign')}
        </button>}
        {showCompleteDemoSign && <button className="btn btn-sm" disabled={busy('completeEsign')} onClick={() => runAction(sheet.id, 'completeEsign')}>
          {busy('completeEsign') ? '…' : t('common.completeSign')}
        </button>}
        {showPublish && <button className="btn btn-sm" disabled={busy('publish')} onClick={() => runAction(sheet.id, 'publish')}>
          {busy('publish') ? '…' : t('common.publish')}
        </button>}
      </div>
    )
  }

  const columns: DataTableColumn<BillingSheet>[] = [
    {
      key: 'contract',
      header: t('col.contract'),
      sortable: true,
      sortValue: (r) => r.contract_code,
      render: (r) => (
        <Link to={`/billing/${r.id}`} className="link-primary cell-mono">
          {r.contract_code}
        </Link>
      ),
    },
    { key: 'period', header: t('col.period'), sortable: true, sortValue: (r) => r.period, render: (r) => formatPeriod(r.period) },
    {
      key: 'total',
      header: t('col.total'),
      sortable: true,
      sortValue: (r) => r.total,
      render: (r) => `${formatNumber(r.total, locale)} ${t('billing.currency')}`,
    },
    { key: 'approval', header: t('col.approval'), render: (r) => <StatusBadge status={r.approval_status} /> },
    { key: 'signing', header: t('col.signing'), render: (r) => <StatusBadge status={r.signing_status} /> },
    { key: 'issuance', header: t('col.issuance'), render: (r) => <StatusBadge status={r.issuance_status} /> },
    { key: 'actions', header: t('col.actions'), render: (r) => renderActions(r) },
  ]

  return (
    <div className="page-enter">
      <PageHeader
        eyebrow={t('uc.paymentStatements')}
        title={t('page.billing.title')}
        subtitle={isDemoMode ? `${t('page.billing.subtitle')} ${t('page.esign.demoNotice')}` : t('page.billing.subtitle')}
        actions={canGenerateBilling ? (
          <PageCreateToggle
            open={generatorOpen}
            panelId="billing-generate-panel"
            openLabel={t('common.generate')}
            closeLabel={t('common.cancel')}
            onToggle={() => setGeneratorOpen((open) => !open)}
          />
        ) : undefined}
      />

      {canGenerateBilling && <section className="card create-record-panel" id="billing-generate-panel" hidden={!generatorOpen} aria-labelledby="billing-generate-title">
        <div className="card-header">
          <div>
            <h2 className="card-title" id="billing-generate-title">{t('billing.generateTitle')}</h2>
            <p className="card-subtitle">{t('billing.generateDescription')}</p>
          </div>
        </div>
        {(contracts.error || periods.error) && <div className="alert alert-error" role="alert">{contracts.error || periods.error}</div>}
        <form className="form-grid create-record-form billing-generate-form" onSubmit={generateSelected}>
          <div className="form-field">
            <label htmlFor="billing-contract">{t('col.contract')}</label>
            <select id="billing-contract" className="input" value={contractCode} onChange={(event) => setContractCode(event.target.value)} required disabled={contracts.loading}>
              <option value="">{t('billing.selectContract')}</option>
              {eligibleContracts.map((contract) => <option key={contract.id} value={contract.code}>{contract.code} — {contract.title}</option>)}
            </select>
            {!contracts.loading && eligibleContracts.length === 0 && <small className="form-hint">{t('billing.noEligibleContracts')}</small>}
          </div>
          <div className="form-field">
            <label htmlFor="billing-period">{t('col.period')}</label>
            <select id="billing-period" className="input" value={period} onChange={(event) => setPeriod(event.target.value)} required disabled={periods.loading || !contractCode}>
              <option value="">{t('billing.selectPeriod')}</option>
              {availablePeriods.map((item) => <option key={item.id} value={item.period}>{formatPeriod(item.period)} — {t(item.status === 'LOCKED' ? 'status.LOCKED' : 'status.RECONCILED')}</option>)}
            </select>
            {!periods.loading && availablePeriods.length === 0 && <small className="form-hint">{billablePeriods.length === 0 ? t('billing.noEligiblePeriods') : t('billing.noPeriodsLeft')}</small>}
          </div>
          <div>
            <button className="btn" type="submit" disabled={generating || contracts.loading || periods.loading || !contractCode || !period}>
              {generating ? t('common.generating') : t('common.generate')}
            </button>
          </div>
        </form>
      </section>}

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">{t('card.billingSheets')}</h3>
            <p className="card-subtitle">
              {interpolate(t('card.billingSheetsCount'), { count: sheets.data?.length ?? 0 })}
            </p>
          </div>
        </div>
        {sheets.loading ? (
          <TableSkeleton rows={4} />
        ) : (
          <DataTable
            columns={columns}
            data={sheets.data ?? []}
            rowKey={(r) => r.id}
            searchKeys={(r) => `${r.contract_code} ${r.period} ${r.approval_status}`}
            searchPlaceholder={t('search.billing')}
            emptyTitle={t('empty.noBilling')}
            emptyDescription={t('empty.noBillingDesc')}
          />
        )}
      </div>
    </div>
  )
}
