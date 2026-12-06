import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { customersApi } from '@/api/modules'
import { useAsync } from '@/hooks/useAsync'
import { useLocale } from '@/context/LocaleContext'
import { DetailSkeleton, PageHeader, StatusBadge, StatCard } from '@/components/ui'
import DataTable, { type DataTableColumn } from '@/components/ui/DataTable'
import { Icons } from '@/components/ui/icons'
import { formatNumber } from '@/i18n/helpers'
import { interpolate } from '@/i18n/messages'
import { trackRecentEntity } from '@/lib/recentEntities'
import type { Contract } from '@/types/domain'
import { useAuth } from '@/context/AuthContext'
import { useToast } from '@/context/ToastContext'
import type { CustomerPortalAccount } from '@/api/modules/customers'

export default function CustomerDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { t, locale } = useLocale()
  const { hasRole } = useAuth()
  const { showToast } = useToast()
  const isAdmin = hasRole('ADMIN')
  const [portalAccounts, setPortalAccounts] = useState<CustomerPortalAccount[]>([])
  const [portalAccountsLoading, setPortalAccountsLoading] = useState(false)
  const [portalAccountRefresh, setPortalAccountRefresh] = useState(0)
  const [portalSubject, setPortalSubject] = useState('')
  const [verificationNote, setVerificationNote] = useState('')
  const [portalAccountSaving, setPortalAccountSaving] = useState(false)

  const overview = useAsync(async () => (await customersApi.overview(id!)).data, [id])

  useEffect(() => {
    if (!id || !isAdmin) return
    let current = true
    setPortalAccountsLoading(true)
    customersApi.portalAccounts(id)
      .then(({ data }) => { if (current) setPortalAccounts(data) })
      .catch((error: unknown) => {
        if (current) showToast('error', 'Could not load portal identities', error instanceof Error ? error.message : undefined)
      })
      .finally(() => { if (current) setPortalAccountsLoading(false) })
    return () => { current = false }
  }, [id, isAdmin, portalAccountRefresh, showToast])

  async function linkPortalIdentity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!id) return
    setPortalAccountSaving(true)
    try {
      await customersApi.linkPortalAccount(id, {
        oidc_subject: portalSubject,
        verification_note: verificationNote.trim(),
      })
      setPortalSubject('')
      setVerificationNote('')
      setPortalAccountRefresh((version) => version + 1)
      showToast('success', 'Verified portal identity linked')
    } catch (error) {
      showToast('error', 'Could not link portal identity', error instanceof Error ? error.message : undefined)
    } finally {
      setPortalAccountSaving(false)
    }
  }

  async function revokePortalIdentity(account: CustomerPortalAccount) {
    if (!id || !window.confirm(`Revoke portal access for ${account.oidc_subject}?`)) return
    try {
      await customersApi.revokePortalAccount(id, account.id)
      setPortalAccountRefresh((version) => version + 1)
      showToast('success', 'Portal identity access revoked')
    } catch (error) {
      showToast('error', 'Could not revoke portal identity', error instanceof Error ? error.message : undefined)
    }
  }

  useEffect(() => {
    const customer = overview.data?.customer
    if (!customer) return
    trackRecentEntity({
      id: customer.id,
      type: 'customer',
      label: `${customer.code} — ${customer.name}`,
      hint: customer.status,
      to: `/customers/${customer.id}`,
    })
  }, [overview.data])

  const contractColumns: DataTableColumn<Contract>[] = [
    {
      key: 'code',
      header: t('col.code'),
      sortable: true,
      sortValue: (r) => r.code,
      render: (r) => (
        <Link to={`/contracts/${r.id}`} className="link-primary cell-mono">
          {r.code} {Icons.external}
        </Link>
      ),
    },
    {
      key: 'status',
      header: t('col.status'),
      sortable: true,
      sortValue: (r) => r.status,
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'from',
      header: t('col.from'),
      sortable: true,
      sortValue: (r) => r.effective_from,
      render: (r) => r.effective_from,
    },
    {
      key: 'to',
      header: t('col.to'),
      render: (r) => r.effective_to,
    },
    {
      key: 'value',
      header: t('col.value'),
      sortable: true,
      sortValue: (r) => r.total_value,
      render: (r) => formatNumber(r.total_value, locale),
    },
  ]

  if (overview.loading) return <DetailSkeleton />
  if (overview.error || !overview.data) {
    return (
      <div>
        <PageHeader title={t('error.customerNotFound')} subtitle={overview.error ?? t('error.invalidId')} />
        <button className="btn btn-secondary" onClick={() => navigate('/customers')}>
          {Icons.arrowLeft} {t('detail.backToCustomers')}
        </button>
      </div>
    )
  }

  const { customer, contracts, price_list_count, billing_sheet_count } = overview.data

  return (
    <div className="page-enter">
      <Link to="/customers" className="back-link">
        {Icons.arrowLeft} {t('detail.backToCustomers')}
      </Link>

      <PageHeader
        eyebrow={t('detail.customer360')}
        title={customer.name}
        subtitle={`${customer.code} · ${customer.tax_code ?? t('detail.noTaxCode')}`}
      />

      <div className="grid-stats">
        <StatCard label={t('nav.contracts')} value={contracts.length} icon={Icons.contracts} />
        <StatCard label={t('nav.pricing')} value={price_list_count} icon={Icons.pricing} />
        <StatCard label={t('nav.billing')} value={billing_sheet_count} icon={Icons.billing} />
        <StatCard label={t('detail.accountStatus')} value={customer.status} icon={Icons.customers} />
      </div>

      <div className="detail-grid">
        <div className="card">
          <div className="card-header"><h3 className="card-title">{t('card.accountDetails')}</h3></div>
          <dl className="detail-list">
            <div><dt>{t('col.code')}</dt><dd className="cell-mono">{customer.code}</dd></div>
            <div><dt>{t('detail.status')}</dt><dd><StatusBadge status={customer.status} /></dd></div>
            <div><dt>{t('detail.representative')}</dt><dd>{customer.representative ?? t('common.none')}</dd></div>
            <div><dt>{t('detail.email')}</dt><dd>{customer.contact_email ?? t('common.none')}</dd></div>
            <div><dt>{t('detail.phone')}</dt><dd>{customer.contact_phone ?? t('common.none')}</dd></div>
            <div><dt>{t('detail.address')}</dt><dd>{customer.address ?? t('common.none')}</dd></div>
          </dl>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">{t('card.linkedContracts')}</h3>
              <p className="card-subtitle">
                {interpolate(t('card.linkedContractsCount'), { count: contracts.length })}
              </p>
            </div>
          </div>
          <DataTable
            columns={contractColumns}
            data={contracts}
            rowKey={(r) => r.id}
            searchKeys={(r) => `${r.code} ${r.status} ${r.title}`}
            searchPlaceholder={t('search.contracts')}
            emptyTitle={t('empty.noLinkedContracts')}
            emptyDescription={t('empty.noLinkedContractsDesc')}
          />
        </div>
      </div>

      {isAdmin && (
        <section className="card" aria-labelledby="portal-access-title" style={{ marginTop: 24 }}>
          <div className="card-header">
            <div>
              <h3 className="card-title" id="portal-access-title">Verified customer portal access</h3>
              <p className="card-subtitle">Link an OIDC subject only after verifying the person with the customer through your approved out-of-band process.</p>
            </div>
          </div>
          <div className="alert alert-info" role="note">
            Identity verification is recorded by an administrator; this application does not independently verify the person with your identity provider or the customer.
          </div>
          <form className="form-grid" onSubmit={(event) => void linkPortalIdentity(event)}>
            <div className="form-grid-2">
              <div className="form-field">
                <label htmlFor="portal-oidc-subject">OIDC subject (sub)</label>
                <input id="portal-oidc-subject" className="input" minLength={1} maxLength={128} required value={portalSubject} onChange={(event) => setPortalSubject(event.target.value)} />
              </div>
              <div className="form-field">
                <label htmlFor="portal-verification-note">Verification record reference</label>
                <input id="portal-verification-note" className="input" minLength={8} maxLength={500} required value={verificationNote} onChange={(event) => setVerificationNote(event.target.value)} placeholder="e.g. case number or approved verification record" />
              </div>
            </div>
            <div className="quote-form-actions">
              <span>Subjects can be linked to one active customer at a time. Revocations are retained in the audit history.</span>
              <button className="btn" type="submit" disabled={portalAccountSaving || customer.status !== 'ACTIVE'}>
                {portalAccountSaving ? 'Saving…' : 'Verify and link'}
              </button>
            </div>
          </form>
          <div style={{ marginTop: 20 }}>
            {portalAccountsLoading ? <p>Loading portal access…</p> : portalAccounts.length === 0 ? (
              <p>No portal identities are linked to this customer.</p>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>OIDC subject</th><th>Status</th><th>Verified by</th><th>Verification record</th><th>Action</th></tr></thead>
                  <tbody>{portalAccounts.map((account) => (
                    <tr key={account.id}>
                      <td className="cell-mono">{account.oidc_subject}</td>
                      <td><StatusBadge status={account.active ? 'ACTIVE' : 'REVOKED'} /></td>
                      <td>{account.verified_by}</td>
                      <td>{account.verification_note}</td>
                      <td>{account.active ? <button className="btn btn-secondary btn-sm" type="button" onClick={() => void revokePortalIdentity(account)}>Revoke access</button> : '—'}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  )
}
