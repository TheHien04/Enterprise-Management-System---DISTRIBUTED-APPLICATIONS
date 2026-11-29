import { renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { LocaleProvider, useLocale } from './LocaleContext'

describe('English-only locale', () => {
  afterEach(() => {
    localStorage.clear()
    document.documentElement.lang = ''
  })

  it('overrides a previously saved Vietnamese locale and uses English copy', () => {
    localStorage.setItem('udpt_locale', 'vi')

    const { result } = renderHook(() => useLocale(), {
      wrapper: ({ children }) => <LocaleProvider>{children}</LocaleProvider>,
    })

    expect(result.current.locale).toBe('en')
    expect(result.current.t('common.skipToContent')).toBe('Skip to content')
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem('udpt_locale')).toBe('en')
  })
})
