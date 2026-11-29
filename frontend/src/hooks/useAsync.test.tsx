import { act, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { useAsync } from './useAsync'

const pending: { key: string; resolve: (value: string) => void }[] = []

function AsyncProbe({ requestKey }: { requestKey: string }) {
  const state = useAsync(
    () => new Promise<string>((resolve) => pending.push({ key: requestKey, resolve })),
    [requestKey],
  )
  return <output>{state.data ?? 'loading'}</output>
}

describe('useAsync request ordering', () => {
  it('ignores a late response from an older dependency value', async () => {
    pending.length = 0
    const view = render(<AsyncProbe requestKey="old" />)
    await waitFor(() => expect(pending.some((request) => request.key === 'old')).toBe(true))

    view.rerender(<AsyncProbe requestKey="new" />)
    await waitFor(() => expect(pending.some((request) => request.key === 'new')).toBe(true))

    const newest = pending.find((request) => request.key === 'new')!
    await act(async () => newest.resolve('new response'))
    expect(await screen.findByText('new response')).toBeInTheDocument()

    const oldest = pending.find((request) => request.key === 'old')!
    await act(async () => oldest.resolve('stale response'))
    expect(screen.getByText('new response')).toBeInTheDocument()
    expect(screen.queryByText('stale response')).not.toBeInTheDocument()
  })
})
