import { CalendarDays, Check, Clock3 } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError } from '../../api/client'
import { intelligenceApi } from '../../api/intelligence'
import type { LearningPlan as Plan, PlanDuration, PlanOptions, Role, Task } from '../../api/intelligence'
import { pageHref } from '../../navigation'
import { AssessmentHeading, AssessmentLoad, requestError, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { intelligenceHref, RecommendationLinks, showAttempt, taskLabels } from './shared'

const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const objectiveKinds = ['diagnostic', 'targeted_practice', 'timed_practice']
const today = () => {
  const date = new Date()
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const dayLabel = (value: string) => new Intl.DateTimeFormat('en-IN', {
  weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
}).format(new Date(value))

export function LearningPlan({ id, onSessionExpired }: SessionAware & { id?: string }) {
  const request = useCallback((signal: AbortSignal) => intelligenceApi.plans(id, signal), [id])
  const roles = useAssessmentLoad(intelligenceApi.roles, onSessionExpired)
  const plans = useAssessmentLoad(request, onSessionExpired)

  function generated() {
    if (id) window.location.hash = pageHref('learning-plan')
    else plans.refresh()
  }

  return (
    <>
      <AssessmentHeading title="Learning Plan" detail="Schedule practice around your availability and track completed study." />
      <div className="intelligence-stack">
        {roles.data ? (
          <PlanForm roles={roles.data.roles} primary={roles.data.primary_role} existing={plans.data?.selected ?? null}
            onCreated={generated} onSessionExpired={onSessionExpired} />
        ) : <AssessmentLoad error={roles.error} retry={roles.retry} label="Loading role benchmarks…" />}
        {plans.data && plans.error && <AssessmentLoad error={plans.error} retry={plans.refresh} />}
        {plans.data ? (
          <>
            {plans.data.selected
              ? <PlanCalendar key={plans.data.selected.id} plan={plans.data.selected} refresh={plans.refresh} onSessionExpired={onSessionExpired} />
              : <section className="panel assessment-panel"><h2>Your study schedule</h2><p className="assessment-muted">Generate a plan to see study tasks based on your role and current evidence.</p></section>}
            {plans.data.history.length > 0 && (
              <section className="panel assessment-panel">
                <h2>Previous plans</h2>
                {id && <a className="text-link" href={pageHref('learning-plan')}>Return to the active plan</a>}
                <ul className="assessment-list">
                  {plans.data.history.map((plan) => (
                    <li key={plan.id}>
                      <div><strong>{plan.role.title}</strong><p>{dayLabel(plan.start_on)} · {plan.duration_days} days · {plan.progress.verified} verified · {plan.progress.manual} self-reported</p></div>
                      <a className="text-link" href={intelligenceHref('learning-plan', { id: plan.id })} aria-current={plan.id === id ? 'page' : undefined}>View archived plan</a>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        ) : <AssessmentLoad error={plans.error} retry={plans.retry} label="Loading your study schedule…" />}
      </div>
    </>
  )
}

function PlanForm({ roles, primary, existing, onCreated, onSessionExpired }: SessionAware & {
  roles: Role[]; primary: string; existing: Plan | null; onCreated: () => void
}) {
  const [role, setRole] = useState(primary)
  const [minutes, setMinutes] = useState('30')
  const [duration, setDuration] = useState<PlanDuration>(7)
  const [days, setDays] = useState([1, 2, 3, 4, 5])
  const [start, setStart] = useState(today)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState(false)
  const attempt = useRef<{ key: string; payload: string } | null>(null)

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    if (!days.length) { setError('Select at least one study day.'); return }
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      const schedule: Omit<PlanOptions, 'request_id'> = {
        role, minutes_per_day: Number(minutes), duration_days: duration, study_days: days, start_on: start,
      }
      const payload = JSON.stringify(schedule)
      if (attempt.current?.payload !== payload) attempt.current = { key: crypto.randomUUID(), payload }
      await intelligenceApi.createPlan({ ...schedule, request_id: attempt.current.key })
      attempt.current = null
      setSaved(true)
      onCreated()
    } catch (failure) {
      const messages = failure instanceof ApiError ? Object.values(failure.fields).join(' ') : ''
      setError(messages || requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="panel assessment-panel" onSubmit={generate}>
      <h2>Plan preferences</h2>
      <fieldset disabled={busy} className="intelligence-plan-fields">
        <legend className="visually-hidden">Study schedule preferences</legend>
        <div className="intelligence-toolbar">
          <label className="assessment-field">Target role
            <select value={role} onChange={(event) => setRole(event.currentTarget.value)}>
              {roles.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}
            </select>
          </label>
          <label className="assessment-field">Minutes per study day
            <input type="number" min={1} max={1440} required value={minutes} onChange={(event) => setMinutes(event.currentTarget.value)} />
          </label>
          <label className="assessment-field">Plan duration
            <select value={duration} onChange={(event) => setDuration(Number(event.currentTarget.value) as PlanDuration)}>
              <option value={7}>7 days</option><option value={14}>14 days</option><option value={30}>30 days</option>
            </select>
          </label>
          <label className="assessment-field">Start date
            <input type="date" required value={start} onChange={(event) => setStart(event.currentTarget.value)} />
          </label>
        </div>
        <fieldset className="intelligence-weekdays">
          <legend>Preferred study days</legend>
          <div>{weekdays.map((label, index) => (
            <label key={label}><input type="checkbox" checked={days.includes(index + 1)}
              onChange={(event) => setDays(event.currentTarget.checked ? [...days, index + 1].sort() : days.filter((day) => day !== index + 1))} /> {label}</label>
          ))}</div>
        </fieldset>
      </fieldset>
      {existing && <p className="assessment-muted">Generating a revised plan archives the previous schedule and preserves its completed tasks.</p>}
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
      {saved && <p role="status" className="form-notice notice-success">Learning plan saved.</p>}
      <button type="submit" disabled={busy} className="primary-button intelligence-generate">
        <CalendarDays size={17} aria-hidden="true" /> {busy ? 'Generating…' : existing ? 'Generate a revised plan' : 'Generate plan'}
      </button>
    </form>
  )
}

function PlanCalendar({ plan, refresh, onSessionExpired }: SessionAware & { plan: Plan; refresh: () => void }) {
  const [week, setWeek] = useState('all')
  const [day, setDay] = useState('all')
  const weekCount = Math.ceil(plan.duration_days / 7)
  const dates = [...new Set(plan.tasks.map((task) => task.scheduled_on))]
  const inWeek = (date: string) => week === 'all' ||
    Math.floor((Date.parse(date) - Date.parse(plan.start_on)) / 604800000) === Number(week)
  const visible = dates.filter((date) => (day === 'all' || day === date) && inWeek(date))

  return (
    <section className="panel assessment-panel intelligence-calendar">
      <header className="assessment-section-header">
        <div><h2>{plan.archived_at ? 'Archived study schedule' : 'Your study schedule'}</h2><p>{plan.role.title} · {plan.minutes_per_day} min per study day</p></div>
      </header>
      <div className="planner-progress">
        <div><strong>{plan.progress.manual + plan.progress.verified} of {plan.progress.total} tasks complete</strong><span>{plan.progress.pending} pending</span></div>
        <progress max={plan.progress.total || 1} value={plan.progress.manual + plan.progress.verified} aria-label="Plan completion" />
      </div>
      <dl className="result-metrics">
        <div><dt>Assessment-verified</dt><dd>{plan.progress.verified}</dd></div>
        <div><dt>Self-reported</dt><dd>{plan.progress.manual}</dd></div>
        <div><dt>Pending</dt><dd>{plan.progress.pending}</dd></div>
        <div><dt>Total tasks</dt><dd>{plan.progress.total}</dd></div>
      </dl>
      <div className="intelligence-toolbar">
        <label className="assessment-field">Plan week
          <select value={week} onChange={(event) => { setWeek(event.currentTarget.value); setDay('all') }}>
            <option value="all">All weeks</option>
            {Array.from({ length: weekCount }, (_, index) => <option key={index} value={index}>Week {index + 1}</option>)}
          </select>
        </label>
        <label className="assessment-field">Study date
          <select value={day} onChange={(event) => setDay(event.currentTarget.value)}>
            <option value="all">All study dates</option>
            {dates.filter(inWeek).map((date) => <option key={date} value={date}>{dayLabel(date)}</option>)}
          </select>
        </label>
      </div>
      {visible.map((date) => (
        <section key={date} className="intelligence-day">
          <h3>{dayLabel(date)}</h3>
          {plan.tasks.filter((task) => task.scheduled_on === date).map((task) =>
            <TaskCard key={task.id} entry={task} plan={plan} refresh={refresh} onSessionExpired={onSessionExpired} />)}
        </section>
      ))}
      {!visible.length && <p className="assessment-muted">No study tasks are scheduled for this selection.</p>}
    </section>
  )
}

function TaskCard({ entry, plan, refresh, onSessionExpired }: SessionAware & { entry: Task; plan: Plan; refresh: () => void }) {
  const [date, setDate] = useState(entry.scheduled_on)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const row = entry.task
  const objective = objectiveKinds.includes(row.kind)
  async function handle(action: 'start' | 'move' | 'complete') {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      if (action === 'start') {
        const result = await intelligenceApi.startTask(entry.id)
        showAttempt(result.id, result.completed_at !== null)
      } else {
        if (action === 'move') await intelligenceApi.move(entry.id, date)
        if (action === 'complete') await intelligenceApi.complete(entry.id)
        refresh()
      }
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }
  return (
    <article className="intelligence-task">
      <div className="intelligence-topic-header">
        <h4>{taskLabels[row.kind]} · {row.label}</h4>
        <span className="intelligence-chip">{entry.completion === 'verified' ? 'Assessment verified'
          : entry.completion === 'manual' ? 'Self-reported complete' : 'Pending'}</span>
      </div>
      <p className="assessment-muted"><Clock3 size={14} aria-hidden="true" /> {entry.minutes} min · Priority {row.priority}{row.practice ? ` · ${row.practice.difficulty}` : ''}</p>
      <p><strong>{row.objective}</strong></p><p>{row.reason}</p><p><strong>Complete when</strong> {row.criteria}</p>
      {row.kind === 'concept_revision' && row.resource && <p>{row.resource.summary} {row.resource.exercise}</p>}
      <RecommendationLinks row={row} />
      {!entry.completion && !plan.archived_at && (
        <div className="intelligence-task-actions">
          <button type="button" className="secondary-button" disabled={busy} onClick={() => void handle(objective ? 'start' : 'complete')}>
            {!objective && <Check size={16} aria-hidden="true" />}
            {objective ? entry.attempt_id ? 'Resume task assessment' : 'Start task assessment' : 'Mark study complete'}
          </button>
          <form onSubmit={(event) => { event.preventDefault(); void handle('move') }}>
            <label className="assessment-field">Move task to
              <input type="date" required min={plan.start_on} max={plan.end_on} value={date} onChange={(event) => setDate(event.currentTarget.value)} />
            </label>
            <button type="submit" className="secondary-button" disabled={busy || date === entry.scheduled_on}>Move task</button>
          </form>
        </div>
      )}
      {entry.attempt_id && entry.completion === 'verified' && <a className="text-link" href={intelligenceHref('assessment-result', { id: entry.attempt_id })}>View verified assessment</a>}
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
    </article>
  )
}
