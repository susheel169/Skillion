import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, errorMessage } from '../../api/client'
import { ErrorNotice, LoadingCard } from '../../components/ui/primitives'
import { pageHref } from '../../navigation'

export interface SessionAware {
  onSessionExpired: () => void
}

export const difficulties = ['easy', 'medium', 'hard'] as const
export const counts = [10, 20, 30] as const

export function titleCase(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1)
}

export function duration(seconds: number) {
  const minutes = Math.floor(seconds / 60)
  return `${minutes}m ${String(seconds % 60).padStart(2, '0')}s`
}

export function dateLabel(date: string | null) {
  if (!date) return 'In progress'
  return new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(date))
}

export function attemptHref(id: string) {
  return `${pageHref('assessment-attempt')}?id=${encodeURIComponent(id)}`
}

export function resultHref(id: string) {
  return `${pageHref('assessment-result')}?id=${encodeURIComponent(id)}`
}

export function requestError(failure: unknown, onSessionExpired: () => void) {
  if (failure instanceof ApiError && failure.status === 401) {
    onSessionExpired()
    return ''
  }
  return errorMessage(failure)
}

export function useAssessmentLoad<T>(
  request: (signal: AbortSignal) => Promise<T>,
  onSessionExpired: () => void,
  enabled = true,
) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    request(controller.signal).then((response) => {
      if (!controller.signal.aborted) {
        setData(response)
        setError('')
      }
    }).catch((failure: unknown) => {
      if (!controller.signal.aborted) setError(requestError(failure, onSessionExpired))
    })
    return () => controller.abort()
  }, [enabled, request, onSessionExpired, revision])

  function refresh() {
    setError('')
    setRevision((previous) => previous + 1)
  }
  function retry() {
    setData(null)
    refresh()
  }

  return { data, error, retry, refresh }
}

export function AssessmentHeading({
  title, detail, children,
}: { title: string; detail?: string; children?: ReactNode }) {
  return (
    <div className="page-heading">
      <div>
        <h1 id="page-heading" tabIndex={-1}>{title}</h1>
        {detail && <p>{detail}</p>}
      </div>
      {children}
    </div>
  )
}

export function AssessmentLoad({
  error, retry, label = 'Loading assessments…',
}: { error: string; retry: () => void; label?: string }) {
  return error ? <section className="panel assessment-panel"><ErrorNotice message={error} onRetry={retry} /></section>
    : <LoadingCard label={label} />
}
