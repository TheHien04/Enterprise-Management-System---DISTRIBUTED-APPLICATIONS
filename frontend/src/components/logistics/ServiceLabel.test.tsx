import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import ServiceLabel from './ServiceLabel'

describe('ServiceLabel', () => {
  it('shows the service name and makes its code and unit easy to identify', () => {
    const services = new Map([[
      'DV001', { id: 'service-1', code: 'DV001', name: '20 ft container handling', unit: 'Container' },
    ]])
    render(<ServiceLabel code="DV001" services={services} />)

    expect(screen.getByText('20 ft container handling')).toBeInTheDocument()
    expect(screen.getByText('DV001 · unit: container')).toBeInTheDocument()
  })

  it('keeps an unknown service code visible when there is no catalog match', () => {
    render(<ServiceLabel code="NEW001" services={new Map()} />)
    expect(screen.getAllByText('NEW001')).toHaveLength(2)
  })
})
