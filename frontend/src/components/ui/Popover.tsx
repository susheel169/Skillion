import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Check, Monitor, Moon, Sun } from 'lucide-react'
import { preferences, setTheme, useTheme } from '../../theme'
import { IconButton } from './primitives'

export function Popover({ label, trigger, children, className }: {
  label: string
  trigger: ReactNode
  children: (close: () => void) => ReactNode
  className?: string
}) {
  const id = useId()
  const wrap = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    function outside(event: PointerEvent) {
      if (event.target instanceof Node && !wrap.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])
  function close() {
    setOpen(false)
    button.current?.focus()
  }
  return <div className="popover-wrap" ref={wrap} onKeyDown={(event) => {
    if (event.key === 'Escape' && open) { event.stopPropagation(); close() }
  }} onBlur={(event) => {
    if (event.relatedTarget instanceof Node && !event.currentTarget.contains(event.relatedTarget)) setOpen(false)
  }}>
    <IconButton ref={button} label={label} className={className} aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen(!open)}>
      {trigger}
    </IconButton>
    {open && <div className="ui-popover" id={id} role="group" aria-label={label}>{children(close)}</div>}
  </div>
}

const themeActions = {
  dark: { label: 'Dark', icon: Moon },
  light: { label: 'Light', icon: Sun },
  system: { label: 'System', icon: Monitor },
}

export function ThemeControl() {
  const theme = useTheme()
  const Icon = themeActions[theme].icon
  return <Popover label="Appearance" trigger={<Icon size={17} aria-hidden="true" />}>
    {(close) => <>
      <h2>Appearance</h2>
      {preferences.map((option) => {
        const { icon: ItemIcon, label } = themeActions[option]
        return <button key={option} type="button" className="popover-action" aria-pressed={theme === option} onClick={() => { setTheme(option); close() }}>
          <ItemIcon size={16} aria-hidden="true" />{label}{theme === option && <Check size={15} className="menu-check" aria-hidden="true" />}
        </button>
      })}
    </>}
  </Popover>
}
