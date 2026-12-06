import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { messages } from '@/i18n/messages'
import QuoteRequestsPage from './QuoteRequestsPage'

const mocks = vi.hoisted(() => ({
  roles: [] as string[],
  reload: vi.fn(async () => []),
  showToast: vi.fn(),
  createQuoteRequest: vi.fn(),
  updateQuoteRequest: vi.fn(),
  requests: [] as Array<Record<string, unknown>>,
  translate: (key: string) => key,
}))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    user: { subject: 'customer-subject' },
    hasRole: (...allowedRoles: string[]) => allowedRoles.some((role) => mocks.roles.includes(role)),
  }),
}))

vi.mock('@/context/LocaleContext', () => ({ useLocale: () => ({ t: mocks.translate }) }))
vi.mock('@/context/ToastContext', () => ({ useToast: () => ({ showToast: mocks.showToast }) }))
vi.mock('@/hooks/useAsync', () => ({
  useAsync: () => ({ data: mocks.requests, error: null, loading: false, reload: mocks.reload }),
}))
vi.mock('@/api/modules', () => ({
  operationsApi: {
    listQuoteRequests: vi.fn(),
    listLocations: vi.fn(async ({ q }: { q: string }) => ({
      data: q.toLowerCase().includes('sing')
        ? [{ code: 'SGSIN', name: 'Singapore', country_name: 'Singapore', country_code: 'SG' }]
        : [{ code: 'VNSGN', name: 'Ho Chi Minh City', country_name: 'Viet Nam', country_code: 'VN' }],
    })),
    createQuoteRequest: mocks.createQuoteRequest,
    updateQuoteRequest: mocks.updateQuoteRequest,
  },
}))
vi.mock('@/components/ui', () => ({
  EmptyState: ({ title, description }: { title: string; description: string }) => <div>{title} {description}</div>,
  PageHeader: ({ title }: { title: string }) => <h1>{title}</h1>,
  StatusBadge: ({ status }: { status: string }) => <span>{status}</span>,
}))

function renderPage(path = '/quotes') {
  return render(<MemoryRouter initialEntries={[path]}><QuoteRequestsPage /></MemoryRouter>)
}

describe('QuoteRequestsPage role workflows', () => {
  beforeEach(() => {
    mocks.roles = []
    mocks.requests = []
    mocks.translate = (key) => key
    mocks.reload.mockClear()
    mocks.showToast.mockClear()
    mocks.createQuoteRequest.mockReset()
    mocks.updateQuoteRequest.mockReset()
  })

  it('lets a customer submit a route and cargo brief, while keeping quote and booking limits visible', async () => {
    mocks.roles = ['CUSTOMER']
    mocks.translate = (key) => key === 'quotes.customerNotice' ? messages.en[key] : key
    mocks.createQuoteRequest.mockResolvedValue({ data: { id: 'request-1' } })
    renderPage()

    expect(screen.getByRole('note')).toHaveTextContent('active customer account linked to your login')
    expect(screen.queryByRole('button', { name: 'quotes.review' })).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('quotes.origin'), { target: { value: 'Singapore' } })
    fireEvent.click(await screen.findByRole('button', { name: /Singapore.*SGSIN/ }))
    fireEvent.change(screen.getByLabelText('quotes.destination'), { target: { value: 'Viet Nam' } })
    fireEvent.click(await screen.findByRole('button', { name: /Ho Chi Minh City.*VNSGN/ }))
    fireEvent.change(screen.getByLabelText('quotes.cargo'), {
      target: { value: 'Two pallets, 800 kg, non-hazardous goods' },
    })
    fireEvent.change(screen.getByLabelText('quotes.packageCount'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('quotes.grossWeight'), { target: { value: '800.5' } })
    fireEvent.change(screen.getByLabelText('quotes.volume'), { target: { value: '1.25' } })
    fireEvent.change(screen.getByLabelText('quotes.dangerousGoods'), { target: { value: 'NO' } })
    fireEvent.change(screen.getByLabelText('quotes.specialHandling'), { target: { value: 'Keep dry' } })
    fireEvent.click(screen.getByRole('button', { name: 'quotes.submit' }))

    await waitFor(() => expect(mocks.createQuoteRequest).toHaveBeenCalledWith(expect.objectContaining({
      origin_location_code: 'SGSIN',
      destination_location_code: 'VNSGN',
      transport_mode: 'SEA',
      cargo_description: 'Two pallets, 800 kg, non-hazardous goods',
      package_count: 2,
      gross_weight_kg: 800.5,
      volume_cbm: 1.25,
      dangerous_goods_status: 'NO',
      special_handling_instructions: 'Keep dry',
    })))
    expect(mocks.createQuoteRequest.mock.calls[0][0]).not.toHaveProperty('company_name')
    expect(mocks.showToast).toHaveBeenCalledWith('success', 'quotes.created')
  })

  it('shows the response queue only to Sales and submits status changes', async () => {
    mocks.roles = ['SALES_STAFF']
    mocks.requests = [{
      id: 'request-1',
      customer_id: 'customer-master-id',
      company_name: 'Example Freight',
      customer_verified: true,
      origin_location_code: 'SGSIN',
      destination_location_code: 'VNSGN',
      transport_mode: 'SEA',
      ready_date: '2026-12-12',
      cargo_description: 'Two pallets of non-hazardous goods',
      package_count: 2,
      gross_weight_kg: 800.5,
      volume_cbm: 1.25,
      dangerous_goods_status: 'NO',
      special_handling_instructions: 'Keep dry',
      status: 'NEW',
      response_note: null,
      created_at: '2026-12-06T02:00:00Z',
      updated_at: '2026-12-06T02:00:00Z',
    }]
    mocks.updateQuoteRequest.mockResolvedValue({ data: { ...mocks.requests[0], status: 'UNDER_REVIEW' } })
    renderPage()

    expect(screen.queryByRole('textbox', { name: /company/i })).not.toBeInTheDocument()
    expect(screen.getByText(/2 packages · 800\.5 kg gross · 1\.25 m³/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'quotes.review' }))
    fireEvent.click(screen.getByRole('button', { name: 'quotes.update' }))

    await waitFor(() => expect(mocks.updateQuoteRequest).toHaveBeenCalledWith('request-1', {
      status: 'UNDER_REVIEW',
      response_note: null,
    }))
  })

  it('preselects the freight mode chosen from the public landing page', () => {
    mocks.roles = ['CUSTOMER']
    renderPage('/quotes?mode=AIR')

    expect(screen.getByLabelText('quotes.transportMode')).toHaveValue('AIR')
  })
})
