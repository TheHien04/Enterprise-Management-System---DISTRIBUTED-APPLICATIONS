import type { PointerEvent } from 'react'

const MAX_SHIFT_PX = 6

export function moveHeroWithPointer(event: PointerEvent<HTMLElement>) {
  if (
    event.pointerType !== 'mouse' ||
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  ) {
    return
  }

  const bounds = event.currentTarget.getBoundingClientRect()
  if (!bounds.width || !bounds.height) return

  const normalizedX = (event.clientX - bounds.left) / bounds.width - 0.5
  const normalizedY = (event.clientY - bounds.top) / bounds.height - 0.5

  event.currentTarget.style.setProperty(
    '--pointer-shift-x',
    `${(normalizedX * MAX_SHIFT_PX).toFixed(2)}px`,
  )
  event.currentTarget.style.setProperty(
    '--pointer-shift-y',
    `${(normalizedY * MAX_SHIFT_PX).toFixed(2)}px`,
  )
}

export function resetHeroPointer(event: PointerEvent<HTMLElement>) {
  event.currentTarget.style.setProperty('--pointer-shift-x', '0px')
  event.currentTarget.style.setProperty('--pointer-shift-y', '0px')
}
