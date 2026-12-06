import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ShipmentsPage from './ShipmentsPage'

const mocks = vi.hoisted(() => ({
  roles: ['OPERATIONS'],
  showToast: vi.fn(),
  weatherRiskRequest: vi.fn(async () => ({ data: {
    provider: 'OPEN_METEO' as const,
    forecast_target_at: '2026-12-05T08:00:00Z',
    target_source: 'PLANNED_ARRIVAL' as const,
    sampled_at: '2026-12-05T08:00:00Z',
    weather_code: 95,
    precipitation_probability_pct: 90,
    precipitation_mm: 8,
    wind_speed_kmh: 30,
    wind_gusts_kmh: 75,
    risk_level: 'SEVERE' as const,
    risk_reasons: ['Thunderstorm forecast near the destination'],
    scope_note: 'Destination point only; this is not a route-wide disruption model or ETA prediction.',
  } })),
  shipments: [{
    id: 'shipment-1',
    shipment_reference: 'SHP-DEMO-100',
    carrier_name: 'Example Carrier',
    tracking_reference: 'CONT-100',
    customer_reference: null,
    origin_location_code: 'SGSIN',
    destination_location_code: 'VNSGN',
    planned_departure_at: '2026-12-01T08:00:00Z',
    planned_arrival_at: '2026-12-05T08:00:00Z',
    priority: 'HIGH',
    status: 'IN_TRANSIT',
    risk_level: 'WATCH',
    risk_reason: 'Planned delivery window is within 24 hours',
    estimated_arrival_at: null,
    last_event_at: '2026-12-01T09:00:00Z',
    last_event_code: 'DEPA',
    event_count: 1,
    created_by: 'ops01',
    created_at: '2026-11-30T08:00:00Z',
  }],
  events: [{
    id: 'event-1',
    shipment_id: 'shipment-1',
    event_type: 'TRANSPORT',
    event_classifier_code: 'ACT',
    event_code: 'DEPA',
    milestone: 'DEPARTED',
    event_datetime: '2026-12-01T09:00:00Z',
    event_location_code: 'SGSIN',
    description: 'Departed origin terminal',
    source_provider: 'MANUAL',
    provider_event_id: null,
    created_by: 'ops01',
    created_at: '2026-12-01T09:10:00Z',
  }],
  customerShipmentsRequest: vi.fn(async (offset: number = 0) => ({ data: {
    items: mocks.shipments,
    limit: 50,
    offset,
    has_more: false as boolean,
    next_offset: null as number | null,
  } })),
}))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({ hasRole: (...allowedRoles: string[]) => allowedRoles.some((role) => mocks.roles.includes(role)) }),
}))

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ t: (key: string) => key, locale: 'en' }),
}))

vi.mock('@/context/ToastContext', () => ({ useToast: () => ({ showToast: mocks.showToast }) }))

vi.mock('@/api/modules', () => ({
  operationsApi: {
    listShipments: vi.fn(async () => ({ data: mocks.shipments })),
    listCustomerShipments: (filters?: { offset?: number }) => mocks.customerShipmentsRequest(filters?.offset ?? 0),
    listLocations: vi.fn(async () => ({ data: [
      { code: 'SGSIN', name: 'Singapore', country_name: 'Singapore' },
      { code: 'VNSGN', name: 'Ho Chi Minh City', country_name: 'Viet Nam' },
    ] })),
    listLocationsByCodes: vi.fn(async (codes: string[]) => ({ data: [
      { code: 'SGSIN', name: 'Singapore', country_name: 'Singapore' },
      { code: 'VNSGN', name: 'Ho Chi Minh City', country_name: 'Viet Nam' },
    ].filter((location) => codes.includes(location.code)) })),
    getShipment: vi.fn(async () => ({ data: { shipment: mocks.shipments[0], events: mocks.events } })),
    getCustomerShipment: vi.fn(async () => ({ data: { shipment: mocks.shipments[0], events: mocks.events } })),
    getShipmentWeatherRisk: mocks.weatherRiskRequest,
    createShipment: vi.fn(),
    addShipmentEvent: vi.fn(),
  },
}))

vi.mock('@/hooks/useAsync', async () => {
  const { useCallback, useEffect, useRef, useState } = await import('react')
  return {
    useAsync: (loader: () => Promise<unknown>, deps: unknown[] = []) => {
      const [data, setData] = useState<unknown>(null)
      const [error, setError] = useState<string | null>(null)
      const [loading, setLoading] = useState(true)
      const loaderRef = useRef(loader)
      loaderRef.current = loader
      const run = useCallback(async () => {
        setLoading(true)
        try {
          const value = await loaderRef.current()
          setData(value)
          setError(null)
          return value
        } catch (caught) {
          setError(caught instanceof Error ? caught.message : 'Request failed')
          throw caught
        } finally {
          setLoading(false)
        }
      }, [])
      useEffect(() => { void run().catch(() => undefined) }, deps)
      return { data, error, loading, reload: run }
    },
  }
})

describe('Shipment visibility page', () => {
  beforeEach(() => {
    mocks.roles = ['OPERATIONS']
    mocks.showToast.mockReset()
    mocks.customerShipmentsRequest.mockReset()
    mocks.customerShipmentsRequest.mockImplementation(async (offset: number = 0) => ({ data: {
      items: mocks.shipments,
      limit: 50,
      offset,
      has_more: false,
      next_offset: null as number | null,
    } }))
    mocks.weatherRiskRequest.mockClear()
    mocks.weatherRiskRequest.mockImplementation(async () => ({ data: {
      provider: 'OPEN_METEO',
      forecast_target_at: '2026-12-05T08:00:00Z',
      target_source: 'PLANNED_ARRIVAL',
      sampled_at: '2026-12-05T08:00:00Z',
      weather_code: 95,
      precipitation_probability_pct: 90,
      precipitation_mm: 8,
      wind_speed_kmh: 30,
      wind_gusts_kmh: 75,
      risk_level: 'SEVERE',
      risk_reasons: ['Thunderstorm forecast near the destination'],
      scope_note: 'Destination point only; this is not a route-wide disruption model or ETA prediction.',
    } }))
  })

  it('shows truthful source status and opens the normalized event timeline', async () => {
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    expect(await screen.findByText('SHP-DEMO-100')).toBeInTheDocument()
    expect(screen.getByText('shipments.sourceNotice')).toBeInTheDocument()
    expect(screen.getByText('shipments.riskRule')).toBeInTheDocument()

    fireEvent.click(screen.getAllByRole('button', { name: /SHP-DEMO-100/ })[0])

    expect(await screen.findByText('Departed origin terminal')).toBeInTheDocument()
    expect(screen.getByText('Source: Operations entry · ops01')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('shipments.timeline')).toBeInTheDocument())
  })

  it('hides shipment write actions from read-only directors', async () => {
    mocks.roles = ['DIRECTOR']
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    expect(await screen.findByText('SHP-DEMO-100')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'shipments.add' })).not.toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: /SHP-DEMO-100/ })[0])
    expect(await screen.findByText('Departed origin terminal')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'shipments.addEvent' })).not.toBeInTheDocument()
  })

  it('opens with the risk filter and shipment search requested by the dashboard', async () => {
    render(<MemoryRouter initialEntries={['/shipments?filter=AT_RISK&q=SHP-DEMO-100']}><ShipmentsPage /></MemoryRouter>)

    expect(await screen.findByText('SHP-DEMO-100')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /shipments.atRisk/ })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('textbox', { name: 'common.search' })).toHaveValue('SHP-DEMO-100')
  })

  it('shows the source attribution and renders the requested weather context', async () => {
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    fireEvent.click((await screen.findAllByRole('button', { name: /SHP-DEMO-100/ }))[0])
    expect(await screen.findByText('shipments.weatherTitle')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open-Meteo' })).toHaveAttribute('href', 'https://open-meteo.com/en/license')
    expect(screen.getByRole('link', { name: 'Open-Meteo' }).parentElement).toHaveTextContent('shipments.weatherAttributionSuffix')

    fireEvent.click(screen.getByRole('button', { name: 'shipments.weatherFetch' }))

    await waitFor(() => expect(mocks.weatherRiskRequest).toHaveBeenCalledWith('shipment-1'))
    expect(await screen.findByText('Thunderstorm forecast near the destination')).toBeInTheDocument()
    expect(screen.getByText('Thunderstorm forecast near the destination').closest('.shipment-weather-result'))
      .toHaveClass('shipment-weather-severe')
    expect(screen.getByText(/not a route-wide disruption model/)).toBeInTheDocument()
  })

  it('does not expose weather context to non-operational sales roles', async () => {
    mocks.roles = ['SALES_STAFF']
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    fireEvent.click((await screen.findAllByRole('button', { name: /SHP-DEMO-100/ }))[0])
    expect(await screen.findByText('Departed origin terminal')).toBeInTheDocument()
    expect(screen.queryByText('shipments.weatherTitle')).not.toBeInTheDocument()
  })

  it('explains the customer shipment portal before showing the shipment list', async () => {
    mocks.roles = ['CUSTOMER']
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    expect(await screen.findByRole('heading', { name: 'shipments.customerIntroTitle' })).toBeInTheDocument()
    expect(screen.getByText('shipments.customerIntroDescription')).toBeInTheDocument()
    expect(screen.getByText('shipments.customerIntroStep1')).toBeInTheDocument()
    expect(screen.getByText('shipments.customerSourceNotice')).toBeInTheDocument()
    expect(await screen.findByText('Singapore (SGSIN) → Ho Chi Minh City (VNSGN)')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'shipments.add' })).not.toBeInTheDocument()
  })

  it('loads the next customer shipment page on demand', async () => {
    mocks.roles = ['CUSTOMER']
    const nextShipment = { ...mocks.shipments[0], id: 'shipment-2', shipment_reference: 'SHP-DEMO-101' }
    mocks.customerShipmentsRequest.mockImplementation(async (offset: number = 0) => ({ data: offset === 0
      ? { items: mocks.shipments, limit: 1, offset, has_more: true, next_offset: 1 }
      : { items: [nextShipment], limit: 1, offset, has_more: false, next_offset: null },
    }))
    render(<MemoryRouter><ShipmentsPage /></MemoryRouter>)

    expect(await screen.findByText('SHP-DEMO-100')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'shipments.loadMore' }))
    expect(await screen.findByText('SHP-DEMO-101')).toBeInTheDocument()
    expect(mocks.customerShipmentsRequest).toHaveBeenLastCalledWith(1)
  })
})
