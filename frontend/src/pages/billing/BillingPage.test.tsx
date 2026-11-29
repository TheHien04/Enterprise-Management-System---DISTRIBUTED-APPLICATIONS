import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import BillingPage from './BillingPage'

const mocks = vi.hoisted(() => ({
  showToast: vi.fn(),
  listBilling: vi.fn(),
  listContracts: vi.fn(),
  listPeriods: vi.fn(),
  generate: vi.fn(),
}))

vi.mock('@/api/modules', () => ({
  billingApi: { list: mocks.listBilling, generate: mocks.generate },
  contractsApi: { list: mocks.listContracts },
  operationsApi: { listPeriods: mocks.listPeriods },
}))

vi.mock('@/config/runtimeConfig', () => ({ isDemoMode: true }))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({ hasRole: (...roles: string[]) => roles.includes('ACCOUNTING') }),
}))

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ locale: 'en', t: (key: string) => key }),
}))

vi.mock('@/context/ToastContext', () => ({
  useToast: () => ({ showToast: mocks.showToast }),
}))

vi.mock('@/components/ui', () => ({
  PageHeader: ({ title, actions }: { title: string; actions?: ReactNode }) => <><h1>{title}</h1>{actions}</>,
  PageCreateToggle: ({ open, panelId, openLabel, closeLabel, onToggle }: {
    open: boolean
    panelId: string
    openLabel: string
    closeLabel: string
    onToggle: () => void
  }) => <button type="button" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>{open ? closeLabel : openLabel}</button>,
  StatusBadge: ({ status }: { status: string }) => <span>{status}</span>,
  TableSkeleton: () => <div>Loading table</div>,
}))

vi.mock('@/components/ui/DataTable', () => ({ default: () => <div>Billing statement table</div> }))

describe('BillingPage statement generation', () => {
  beforeEach(() => {
    mocks.showToast.mockReset()
    mocks.listBilling.mockResolvedValue({ data: [] })
    mocks.listContracts.mockResolvedValue({ data: [
      { id: 'contract-active', code: 'HD-ACTIVE', title: 'Active agreement', status: 'ACTIVE' },
      { id: 'contract-draft', code: 'HD-DRAFT', title: 'Draft agreement', status: 'DRAFT' },
    ] })
    mocks.listPeriods.mockResolvedValue({ data: [
      { id: 'period-open', period: '2026-08', status: 'OPEN' },
      { id: 'period-locked', period: '2026-07', status: 'LOCKED' },
    ] })
    mocks.generate.mockResolvedValue({ data: { id: 'sheet-1' } })
  })

  it('generates from an eligible contract and locked period instead of fixed demo values', async () => {
    render(<MemoryRouter><BillingPage /></MemoryRouter>)

    fireEvent.click(screen.getByRole('button', { name: 'common.generate' }))
    const contractSelect = await screen.findByLabelText('col.contract')
    const periodSelect = screen.getByLabelText('col.period')

    expect(within(contractSelect).getByRole('option', { name: /HD-ACTIVE/ })).toBeInTheDocument()
    expect(within(contractSelect).queryByRole('option', { name: /HD-DRAFT/ })).not.toBeInTheDocument()
    expect(within(periodSelect).getByRole('option', { name: /July 2026/ })).toBeInTheDocument()
    expect(within(periodSelect).queryByRole('option', { name: /August 2026/ })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'common.generate' }))
    await waitFor(() => expect(mocks.generate).toHaveBeenCalledWith('HD-ACTIVE', '2026-07'))
  })
})
