import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import CommandPalette from './CommandPalette'

const mocks = vi.hoisted(() => ({
  hasRole: vi.fn(() => true),
  listContracts: vi.fn(async () => ({ data: [] })),
  listCustomers: vi.fn(async () => ({ data: [] })),
}))

vi.mock('@/context/AuthContext', () => ({
  useAuth: () => ({ hasRole: mocks.hasRole }),
}))

vi.mock('@/context/LocaleContext', () => ({
  useLocale: () => ({ t: (key: string) => key }),
}))

vi.mock('@/api/modules', () => ({
  contractsApi: { list: mocks.listContracts },
  customersApi: { list: mocks.listCustomers },
}))

function renderPalette(onClose = vi.fn()) {
  render(
    <MemoryRouter>
      <CommandPalette open onClose={onClose} />
    </MemoryRouter>,
  )
  return onClose
}

describe('CommandPalette keyboard accessibility', () => {
  beforeEach(() => {
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      callback(0)
      return 1
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    localStorage.clear()
  })

  it('focuses the search field and keeps Tab navigation inside the dialog', () => {
    renderPalette()
    const dialog = screen.getByRole('dialog', { name: 'cmd.title' })
    const input = screen.getByRole('combobox', { name: 'cmd.placeholder' })
    expect(input).toHaveFocus()

    const focusable = dialog.querySelectorAll<HTMLElement>(
      'input:not([disabled]), button:not([disabled])',
    )
    const last = focusable[focusable.length - 1]
    last.focus()
    fireEvent.keyDown(last, { key: 'Tab' })
    expect(input).toHaveFocus()

    input.focus()
    fireEvent.keyDown(input, { key: 'Tab', shiftKey: true })
    expect(last).toHaveFocus()
  })

  it('closes on Escape and exposes the active option to assistive technology', () => {
    const onClose = renderPalette()
    const input = screen.getByRole('combobox', { name: 'cmd.placeholder' })
    expect(input).toHaveAttribute('aria-controls', 'command-palette-options')
    expect(input).toHaveAttribute('aria-activedescendant', 'command-option-help-shortcuts')

    fireEvent.keyDown(input, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledOnce()
  })
})
