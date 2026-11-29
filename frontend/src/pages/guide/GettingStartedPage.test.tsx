import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import GettingStartedPage from './GettingStartedPage'

const mocks = vi.hoisted(() => ({ roles: [] as string[] }))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    user: { roles: mocks.roles, username: 'demo-user', fullName: 'Demo User' },
    hasRole: (...roles: string[]) => roles.some((role) => mocks.roles.includes(role)),
  }),
}))

vi.mock('@/context/LocaleContext', () => ({ useLocale: () => ({ t: (key: string) => key }) }))

vi.mock('@/components/ui', () => ({
  PageHeader: ({ title }: { title: string }) => <h1>{title}</h1>,
}))

function renderGuide() {
  return render(<MemoryRouter><GettingStartedPage /></MemoryRouter>)
}

describe('GettingStartedPage', () => {
  beforeEach(() => { mocks.roles = [] })

  it('explains the purpose, stages, demo limitations and the operations role entry point', () => {
    mocks.roles = ['OPERATIONS']
    renderGuide()

    expect(screen.getByRole('heading', { name: 'guide.title' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'guide.workflowTitle' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'guide.dataTitle' })).toBeInTheDocument()
    expect(screen.getByText('guide.dataTotal')).toBeInTheDocument()
    expect(screen.getByText('guide.dataNote')).toBeInTheDocument()
    expect(screen.getByText('guide.scopeSynthetic')).toBeInTheDocument()
    expect(screen.getByText('guide.scopeEsign')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /guide.openShipments/ })).toHaveLength(2)
    expect(screen.getAllByRole('link', { name: /guide.openShipments/ })[0]).toHaveAttribute('href', '/shipments')
    expect(screen.getByRole('link', { name: /guide.openOperations/ })).toHaveAttribute('href', '/operations')
    expect(screen.queryByRole('link', { name: /guide.openBilling/ })).not.toBeInTheDocument()
  })
})
