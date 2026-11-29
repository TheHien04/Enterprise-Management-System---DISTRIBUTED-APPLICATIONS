import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllEnvs()
  vi.resetModules()
})

describe('demo mode switch', () => {
  it('keeps mock signing controls off in production builds', async () => {
    vi.stubEnv('DEV', false)
    vi.stubEnv('VITE_DEMO_MODE', 'false')

    const { isDemoMode } = await import('./demoMode')
    expect(isDemoMode).toBe(false)
  })

  it('enables mock signing in explicit demo builds', async () => {
    vi.stubEnv('DEV', false)
    vi.stubEnv('VITE_DEMO_MODE', 'true')

    const { isDemoMode } = await import('./demoMode')
    expect(isDemoMode).toBe(true)
  })
})
