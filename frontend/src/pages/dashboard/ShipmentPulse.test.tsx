import { render, screen, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { Shipment } from '@/types/domain'
import type { DashboardData } from './useDashboardData'
import ShipmentPulse from './ShipmentPulse'

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ t: (key: string) => key, locale: 'en' }),
}))

const atRiskShipment: Shipment = {
  id: 'shipment-1',
  shipment_reference: 'SHP-DEMO-100',
  carrier_name: 'Example Carrier',
  tracking_reference: 'TRACK-100',
  transport_mode: 'SEA',
  origin_location_code: 'SGSIN',
  destination_location_code: 'VNSGN',
  planned_departure_at: '2026-12-01T08:00:00Z',
  planned_arrival_at: '2026-12-05T08:00:00Z',
  priority: 'HIGH',
  status: 'IN_TRANSIT',
  risk_level: 'WATCH',
  risk_reason: 'Delivery window is approaching',
  last_event_at: '2026-12-05T08:00:00Z',
  event_count: 2,
  created_at: '2026-11-30T08:00:00Z',
}

function makeData(overrides: Partial<DashboardData> = {}): DashboardData {
  return {
    canViewOperations: true,
    shipmentSnapshot: {
      records: [atRiskShipment],
      loading: false,
      error: null,
      reload: vi.fn().mockResolvedValue(undefined),
    },
    ...overrides,
  } as unknown as DashboardData
}

describe('ShipmentPulse', () => {
  it('shows the role-scoped shipment snapshot and links an exception to its filtered record', () => {
    render(<MemoryRouter><ShipmentPulse data={makeData()} /></MemoryRouter>)

    expect(screen.getByRole('heading', { name: 'dash.shipmentPulseTitle' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /SHP-DEMO-100/ })).toHaveAttribute(
      'href',
      '/shipments?filter=AT_RISK&q=SHP-DEMO-100',
    )
    expect(screen.getByText('dash.shipmentLastRecordedEvent')).toBeInTheDocument()
  })

  it('does not show false zero counts when the shipment source fails and allows retry', () => {
    const reload = vi.fn().mockRejectedValue(new Error('offline'))
    render(<MemoryRouter><ShipmentPulse data={makeData({
      shipmentSnapshot: { records: [], loading: false, error: 'offline', reload },
    })} /></MemoryRouter>)

    expect(screen.getByText('dash.shipmentPulseUnavailable')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /dash.shipmentSnapshotCount/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'dash.retryData' }))
    expect(reload).toHaveBeenCalledOnce()
  })

  it('keeps the shipment control tower out of roles without Operations access', () => {
    const { container } = render(<MemoryRouter><ShipmentPulse data={makeData({ canViewOperations: false })} /></MemoryRouter>)
    expect(container).toBeEmptyDOMElement()
  })
})
