import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import LoginPage from './LoginPage'

const mocks = vi.hoisted(() => ({ login: vi.fn() }))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({
    isAuthenticated: false,
    hasRole: () => false,
    login: mocks.login,
    loginWithOidc: vi.fn(),
  }),
}))

vi.mock('@/context/LocaleContext', () => ({ useLocale: () => ({ t: (key: string) => key }) }))

describe('LoginPage demo accounts', () => {
  beforeEach(() => {
    mocks.login.mockReset().mockResolvedValue({
      username: 'customer01',
      roles: ['CUSTOMER'],
      fullName: 'Demo Customer',
    })
  })

  it('offers the customer account and signs it in from the demo shortcut', async () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>,
    )

    fireEvent.click(screen.getByRole('button', { name: /customer01/i }))

    await waitFor(() => {
      expect(mocks.login).toHaveBeenCalledWith('customer01', 'customer01')
    })
  })
})
