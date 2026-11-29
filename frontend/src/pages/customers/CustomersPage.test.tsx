import { fireEvent, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import CustomersPage from './CustomersPage'

const mocks = vi.hoisted(() => ({
  roles: [] as string[],
  reload: vi.fn(),
  showToast: vi.fn(),
  customers: [
    { id: 'customer-1', code: 'KH0001', name: 'Demo Customer', tax_code: null, status: 'ACTIVE' },
    { id: 'customer-2', code: 'KH0002', name: 'Suspended Customer', tax_code: null, status: 'SUSPENDED' },
  ],
}))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    hasRole: (...allowedRoles: string[]) => allowedRoles.some((role) => mocks.roles.includes(role)),
  }),
}))

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ t: (key: string) => key }),
}))

vi.mock('@/context/ToastContext', () => ({
  useToast: () => ({ showToast: mocks.showToast }),
}))

vi.mock('@/hooks/useAsync', () => ({
  useAsync: () => ({
    data: mocks.customers,
    error: null,
    loading: false,
    reload: mocks.reload,
  }),
}))

vi.mock('@/api/modules', () => ({
  customersApi: { list: vi.fn(), create: vi.fn(), suspend: vi.fn() },
}))

vi.mock('@/components/ui', () => ({
  EmptyState: () => <div>No data</div>,
  LoadingState: () => <div>Loading</div>,
  PageHeader: ({ title, actions }: { title: string; actions?: ReactNode }) => <><h1>{title}</h1>{actions}</>,
  PageCreateToggle: ({ open, panelId, openLabel, closeLabel, onToggle }: {
    open: boolean
    panelId: string
    openLabel: string
    closeLabel: string
    onToggle: () => void
  }) => (
    <button type="button" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
      {open ? closeLabel : openLabel}
    </button>
  ),
  StatusBadge: ({ status }: { status: string }) => <span>{status}</span>,
  TableSkeleton: () => <div>Loading table</div>,
}))

function renderCustomersPage() {
  return render(
    <MemoryRouter>
      <CustomersPage />
    </MemoryRouter>,
  )
}

describe('CustomersPage role controls', () => {
  beforeEach(() => {
    mocks.roles = []
    mocks.reload.mockReset()
    mocks.showToast.mockReset()
  })

  it.each(['SALES_STAFF', 'SALES_MANAGER', 'ADMIN'])(
    '%s can create and suspend customers',
    (role) => {
      mocks.roles = [role]
      renderCustomersPage()

      expect(screen.getByRole('button', { name: 'card.newCustomer' })).toHaveAttribute('aria-expanded', 'false')
      expect(screen.queryByRole('button', { name: 'common.create' })).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'common.suspend' })).toBeInTheDocument()
    },
  )

  it('opens the customer composer and filters the directory by status', () => {
    mocks.roles = ['SALES_STAFF']
    renderCustomersPage()

    fireEvent.click(screen.getByRole('button', { name: 'card.newCustomer' }))
    expect(screen.getByRole('button', { name: 'common.create' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /customerFilters\.suspended/ }))
    expect(screen.getByText('Suspended Customer')).toBeInTheDocument()
    expect(screen.queryByText('Demo Customer')).not.toBeInTheDocument()
  })

  it.each(['LEGAL', 'DIRECTOR'])(
    '%s can read the directory without customer write controls',
    (role) => {
      mocks.roles = [role]
      renderCustomersPage()

      expect(screen.getByText('Demo Customer')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'common.create' })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'common.suspend' })).not.toBeInTheDocument()
    },
  )
})
