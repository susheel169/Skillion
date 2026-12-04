import { useSyncExternalStore } from 'react'

export const preferences = ['dark', 'light', 'system'] as const
export type ThemePreference = typeof preferences[number]
const storageKey = 'skillion.theme'
const changeEvent = 'skillion-theme-change'
const system = window.matchMedia('(prefers-color-scheme: dark)')

function valid(value: unknown): value is ThemePreference {
  return value === 'dark' || value === 'light' || value === 'system'
}

function current(): ThemePreference {
  const mode = document.documentElement.dataset.themePreference
  return valid(mode) ? mode : 'dark'
}

function apply(mode: ThemePreference) {
  const dark = mode === 'dark' || (mode === 'system' && system.matches)
  document.documentElement.dataset.themePreference = mode
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0b0f19' : '#f3f5f0')
  window.dispatchEvent(new Event(changeEvent))
}

export function setTheme(mode: ThemePreference) {
  try { localStorage.setItem(storageKey, mode) } catch { /* Theme can still be changed for this page. */ }
  apply(mode)
}

system.addEventListener('change', () => { if (current() === 'system') apply('system') })
window.addEventListener('storage', (event) => {
  if (event.key === storageKey || event.key === null) apply(valid(event.newValue) ? event.newValue : 'dark')
})

export function useTheme() {
  return useSyncExternalStore((callback) => {
    window.addEventListener(changeEvent, callback)
    return () => window.removeEventListener(changeEvent, callback)
  }, current)
}
