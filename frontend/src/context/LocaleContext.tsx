import { createContext, useContext, useEffect, useMemo, type ReactNode } from 'react'
import { messages, type Locale, type MessageKey } from '@/i18n/messages'

interface LocaleContextValue {
  locale: Locale
  t: (key: MessageKey) => string
}

const LocaleContext = createContext<LocaleContextValue | undefined>(undefined)

export function LocaleProvider({ children }: { children: ReactNode }) {
  const locale: Locale = 'en'

  useEffect(() => {
    document.documentElement.lang = 'en'
    localStorage.setItem('udpt_locale', 'en')
  }, [])

  const value = useMemo<LocaleContextValue>(() => ({
    locale,
    t: (key) => messages.en[key],
  }), [])

  return <LocaleContext.Provider value={value}>{children}</LocaleContext.Provider>
}

export function useLocale() {
  const ctx = useContext(LocaleContext)
  if (!ctx) throw new Error('useLocale must be used within LocaleProvider')
  return ctx
}
