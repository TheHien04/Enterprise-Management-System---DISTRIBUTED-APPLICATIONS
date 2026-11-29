import { afterEach, describe, expect, it, vi } from 'vitest'

import { contractsApi } from './contracts'

describe('contractsApi', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('encodes a customer filter as a query parameter', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ success: true, data: [] }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    vi.stubGlobal('fetch', fetchMock)

    await contractsApi.list('customer A&status=active')

    const requestUrl = new URL(fetchMock.mock.calls[0][0], window.location.origin)
    expect(requestUrl.pathname).toBe('/api/v1/contracts')
    expect(requestUrl.searchParams.get('customer_id')).toBe('customer A&status=active')
    expect(requestUrl.searchParams.has('status')).toBe(false)
  })
})
