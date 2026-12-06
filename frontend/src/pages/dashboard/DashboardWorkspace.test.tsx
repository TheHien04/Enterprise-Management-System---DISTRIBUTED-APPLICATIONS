import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import DashboardWorkspace from './DashboardWorkspace'
import type { DashboardData } from './useDashboardData'

function makeDashboardData(overrides: Partial<DashboardData> = {}): DashboardData {
  return {
    user: null,
    role: 'OPERATIONS',
    t: (key) => key,
    loading: false,
    hasDataErrors: false,
    hasPriorityDataErrors: false,
    canViewApprovals: false,
    canViewContracts: false,
    canViewPricing: false,
    canViewOperations: false,
    canViewBilling: false,
    canViewAudit: false,
    inboxCount: 0,
    contractsCount: 0,
    activeContracts: 0,
    pendingReview: 0,
    priceListCount: 0,
    volumeCount: 0,
    openPeriods: 0,
    shipmentSnapshot: {
      records: [],
      loading: false,
      error: null,
      reload: vi.fn().mockResolvedValue([]),
    },
    billingCount: 0,
    unreadCount: 0,
    exceptions: [],
    exceptionCounts: { total: 0, critical: 0, warning: 0, info: 0 },
    expiringContracts: [],
    expiringPriceLists: [],
    flowSteps: [],
    retryAll: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  }
}

function renderWorkspace(data: DashboardData) {
  return render(<MemoryRouter><DashboardWorkspace data={data} /></MemoryRouter>)
}

describe('DashboardWorkspace data states', () => {
  it('does not show a false all-clear when exception sources failed', () => {
    renderWorkspace(makeDashboardData({ hasDataErrors: true, hasPriorityDataErrors: true }))

    expect(screen.getByText('dash.dataLoadWarningTitle')).toBeInTheDocument()
    expect(screen.getByText('dash.cannotConfirmClear')).toBeInTheDocument()
    expect(screen.queryByText('dash.allClear')).not.toBeInTheDocument()
  })

  it('offers a retry and shows only the operations card when that role can access it', () => {
    const data = makeDashboardData({
      hasDataErrors: true,
      canViewOperations: true,
      volumeCount: 4,
      openPeriods: 1,
    })
    renderWorkspace(data)

    fireEvent.click(screen.getByRole('button', { name: 'dash.retryData' }))
    expect(data.retryAll).toHaveBeenCalledOnce()
    expect(screen.getByRole('link', { name: /dash.card.operationsTitle/ })).toHaveAttribute('href', '/operations')
    expect(screen.queryByRole('link', { name: /dash.card.billingTitle/ })).not.toBeInTheDocument()
  })
})
