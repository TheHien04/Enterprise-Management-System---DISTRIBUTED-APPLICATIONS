import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import DashboardOrientation from './DashboardOrientation'

vi.mock('@/context/LocaleContext', () => ({ useLocale: () => ({ t: (key: string) => key }) }))

describe('DashboardOrientation', () => {
  it('explains the freight workflow and links operations to their first relevant page', () => {
    render(<MemoryRouter><DashboardOrientation role="OPERATIONS" /></MemoryRouter>)

    expect(screen.getByRole('heading', { name: 'dash.orientationTitle' })).toBeInTheDocument()
    expect(screen.getByText('dash.orientationDescription')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'dash.orientationStepsLabel' }).querySelectorAll('li')).toHaveLength(4)
    expect(screen.getByRole('link', { name: /dash.orientation.openShipments/ })).toHaveAttribute('href', '/shipments')
    expect(screen.getByRole('link', { name: /dash.orientationGuide/ })).toHaveAttribute('href', '/guide')
  })

  it('points accounting users to billing instead of an unrelated workspace', () => {
    render(<MemoryRouter><DashboardOrientation role="ACCOUNTING" /></MemoryRouter>)

    expect(screen.getByRole('link', { name: /dash.orientation.openBilling/ })).toHaveAttribute('href', '/billing')
  })
})
