import { ArrowUpRight, CircleAlert, Inbox } from 'lucide-react'
import type { ComponentProps, ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { pageHref } from '../../navigation'

export function Brand({ href = pageHref('home') }: { href?: string }) {
  return <a href={href} className="brand" aria-label="Skillion home"><img src="/skillion.svg" alt="" width={34} height={34} /><span>Skillion</span></a>
}

export function IconButton({ label, className, children, ...props }: ComponentProps<'button'> & { label: string }) {
  return <button type="button" className={`icon-button${className ? ` ${className}` : ''}`} aria-label={label} title={label} {...props}>{children}</button>
}

export function ArrowLink({ children, href, prominent = false }: { children: ReactNode; href: string; prominent?: boolean }) {
  return <a href={href} className={prominent ? 'primary-button' : 'text-link'}>{children} <ArrowUpRight aria-hidden="true" size={16} /></a>
}

export function EmptyState({ title, detail, icon: Icon = Inbox, children }: {
  title: string
  detail?: string
  icon?: LucideIcon
  children?: ReactNode
}) {
  return <div className="ui-empty">
    <span className="metric-icon"><Icon size={19} aria-hidden="true" /></span><h3>{title}</h3>{detail && <p>{detail}</p>}{children}
  </div>
}

export function ErrorNotice({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="ui-error">
    <p className="form-notice notice-error" role="alert"><CircleAlert aria-hidden="true" size={16} />{message}</p>
    {onRetry && <button className="secondary-button" type="button" onClick={onRetry}>Try again</button>}
  </div>
}

export function LoadingCard({ label = 'Loading workspace…' }: { label?: string }) {
  return <div className="panel route-loading" role="status">
    <p className="loading-line">{label}</p>
    <div className="skeleton short" aria-hidden="true" />
    <div className="skeleton" aria-hidden="true" />
  </div>
}

export function MetricCard({ label, value, note, icon: Icon, tone = '' }: {
  label: string
  value: number | string | null
  note: string
  icon: LucideIcon
  tone?: string
}) {
  return <article className="panel metric-card">
    <div className="metric-heading"><span className={`metric-icon ${tone}`}><Icon size={17} aria-hidden="true" /></span><h2>{label}</h2></div>
    <p className="metric-value">{value === null ? <><span aria-hidden="true">—</span><span className="visually-hidden">Unavailable</span></> : value}</p>
    <p className="metric-note">{note}</p>
  </article>
}

export function ScoreRing({ value, label, valueLabel }: { value: number; label: string; valueLabel: string }) {
  return <div className="score-ring" role="img" aria-label={`${label}, ${valueLabel} out of 100`}>
    <svg viewBox="0 0 128 128" aria-hidden="true">
      <circle className="score-ring-track" cx="64" cy="64" r="54" />
      {value > 0 && <circle className="score-ring-value" cx="64" cy="64" r="54" pathLength="100" strokeDasharray={`${value} 100`} transform="rotate(-90 64 64)" />}
    </svg>
    <div className="score-ring-text" aria-hidden="true"><strong>{valueLabel}</strong><span>/ 100</span></div>
  </div>
}

export function FilterTabs<T extends string>({ label, value, options, onChange }: {
  label: string
  value: T
  options: { id: T; label: string }[]
  onChange: (value: T) => void
}) {
  return <div className="filter-tabs" role="group" aria-label={label}>
    {options.map((option) => <button key={option.id} className="assessment-choice" type="button" aria-pressed={option.id === value} onClick={() => onChange(option.id)}>{option.label}</button>)}
  </div>
}

export function SuccessNotice({ children }: { children: ReactNode }) {
  return <p className="form-notice notice-success" role="status">{children}</p>
}
