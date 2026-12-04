import { useState } from 'react'
import { isTerminal, statusLabel } from '../../api/recruitment'
import type { SimulationStatus, SimulationSummary } from '../../api/recruitment'
import { pageHref } from '../../navigation'
import { dateLabel, requestError } from '../assessments/shared'

export const recruitmentHome = pageHref('mock-rounds')
export const recruitmentHistory = `${recruitmentHome}?view=history`

export function simulationHref(id: string, view?: string, round?: number) {
  const parameters = new URLSearchParams({ id })
  if (view) parameters.set('view', view)
  if (round) parameters.set('round', String(round))
  return `${recruitmentHome}?${parameters}`
}

export function topicLabel(slug: string) {
  const labels: Record<string, string> = {
    sql: 'SQL', dbms: 'Database management systems', oop: 'Object-oriented programming',
    'c-programming': 'C programming', 'data-structures': 'Data structures and algorithms',
  }
  return labels[slug] ?? slug.charAt(0).toUpperCase() + slug.slice(1).replaceAll('-', ' ')
}

export function StatusLabel({ status }: { status: SimulationStatus }) {
  return <span className={`simulation-status status-${status}`}>{statusLabel[status]}</span>
}

export function SimulationList({ entries }: { entries: SimulationSummary[] }) {
  if (!entries.length) return <p className="assessment-muted section-note">No simulations match this view.</p>
  return (
    <ul className="simulation-list">
      {entries.map((item) => (
        <li key={item.id}>
          <div>
            <h3>{item.title}</h3>
            <p>{item.role} · Started {dateLabel(item.started_at)}</p>
            {item.finished_at && <p>Closed {dateLabel(item.finished_at)}</p>}
            <p>{item.attempted} rounds attempted · {item.qualified} objective rounds qualified</p>
          </div>
          <div className="simulation-list-actions">
            <StatusLabel status={item.status} />
            <a className="text-link" href={simulationHref(item.id, isTerminal(item.status) ? 'report' : undefined)}>
              {isTerminal(item.status) ? 'View report' : 'Resume simulation'}
            </a>
          </div>
        </li>
      ))}
    </ul>
  )
}

export function useRecruitmentAction(onSessionExpired: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function act(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }
  return { act, busy, error }
}
