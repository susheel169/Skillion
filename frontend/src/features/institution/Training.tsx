import { CalendarDays, ClipboardList, ShieldCheck } from 'lucide-react'
import { useCallback, useState } from 'react'
import { institutional } from '../../api/institution'
import type { Cohort, Initiative, TrainingConfig, TrainingStatus } from '../../api/institution'
import { EmptyState, FilterTabs, SuccessNotice } from '../../components/ui/primitives'
import { ApiError } from '../../api/client'
import { AssessmentHeading, AssessmentLoad, requestError, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { pct, showAttempt } from '../intelligence/shared'

const statusLabels = {
  self_reported: 'Self-reported participation', verified: 'Assessment verified', started: 'Started', assigned: 'Assigned',
}
const kinds = {
  diagnostic: 'Diagnostic assessment', practice: 'Targeted practice', timed: 'Timed practice',
  workshop: 'Workshop', mock_prep: 'Recruitment preparation',
}
const transitions: Record<TrainingStatus, Partial<Record<TrainingStatus, string>>> = {
  draft: { published: 'Publish and assign cohort', cancelled: 'Cancel draft' },
  published: { completed: 'Close as completed', cancelled: 'Cancel initiative' },
  completed: { archived: 'Archive initiative' }, cancelled: { archived: 'Archive initiative' }, archived: {},
}
const today = () => new Date().toISOString().slice(0, 10)

export function AssignedTraining({ onSessionExpired }: SessionAware) {
  const load = useAssessmentLoad(institutional.assigned, onSessionExpired)
  const membership = useAssessmentLoad(institutional.membership, onSessionExpired)
  const [busy, setBusy] = useState('')
  const [filter, setFilter] = useState<'all' | 'active' | 'history'>('all')
  const active = (row: NonNullable<typeof load.data>[number]) => row.status === 'published' && row.due >= today()
    && row.participation !== 'verified' && row.participation !== 'self_reported'
  const visible = load.data?.filter((row) => filter === 'all' || active(row) === (filter === 'active')) ?? []
  const [error, setError] = useState('')
  async function participate(id: string, manual: boolean) {
    setBusy(id)
    setError('')
    try {
      if (manual) {
        await institutional.complete(id)
        load.refresh()
      } else {
        const attempt = await institutional.start(id)
        showAttempt(attempt.id, attempt.completed_at !== null)
      }
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy('')
    }
  }
  return (
    <>
      <AssessmentHeading title="Assigned Training" detail="Review cohort activities and your verified or self-reported participation." />
      <div className="intelligence-stack">
        <section className="panel assessment-panel institution-panel">
          <div className="builder-heading"><span className="metric-icon blue"><ShieldCheck size={19} aria-hidden="true" /></span><h2>Verified membership and staff access</h2></div>
          {membership.data ? (
            <>
              <p>{membership.data.institution} · {membership.data.department} · Class of {membership.data.year} · {membership.data.roll}</p>
              <p>Staff with individual summary permission: {membership.data.summary_access.join(', ') || 'None assigned'}.</p>
              <p className="assessment-muted">Individual summaries include preparation evidence and training progress. Written interview responses and account credentials are private.</p>
            </>
          ) : <p>{membership.error || 'Verified membership appears here when an administrator assigns your account.'}</p>}
        </section>
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        {load.data && load.data.length > 0 && <FilterTabs label="Training activity filter" value={filter} onChange={setFilter}
          options={[{ id: 'all', label: 'All activities' }, { id: 'active', label: 'Active and upcoming' }, { id: 'history', label: 'History' }]} />}
        {load.data ? visible.length ? <div className="training-card-grid">{visible.map((row) => {
          const manual = row.kind === 'workshop' || row.kind === 'mock_prep'
          const available = row.status === 'published' && row.starts <= today() && today() <= row.due
          return (
            <article key={row.assignment} className="panel assessment-panel institution-panel training-card">
              <div className="assessment-section-header"><span className="metric-icon"><ClipboardList size={18} aria-hidden="true" /></span><span className={`intelligence-chip training-${row.participation}`}>{statusLabels[row.participation]}</span></div>
              <h2>{row.title}</h2>
              <p>{row.description}</p>
              <p className="assessment-muted">{kinds[row.kind]} · {row.minutes} min · {row.difficulty}</p>
              <p className="training-card-date"><CalendarDays size={16} aria-hidden="true" /> {row.starts} through {row.due} UTC</p>
              {row.score !== null && <p>Scored attempt {row.score}% · Training completion recorded</p>}
              {(available && row.participation === 'assigned' || row.participation === 'started' && row.attempt)
                && <button type="button" disabled={Boolean(busy)} className="primary-button" onClick={() => void participate(row.assignment, manual)}>
                  {manual ? 'Report participation' : row.attempt ? 'Resume or view assessment' : 'Start training assessment'}
                </button>}
              {row.status !== 'published' && <p className="assessment-muted">Initiative {row.status}.</p>}
            </article>
          )
        })}</div> : <section className="panel assessment-panel"><EmptyState title={filter === 'all' ? 'There are no assigned training activities.' : 'No activities in this view'} detail="Published assignments appear here when your institution assigns them to your cohort." /></section> : <AssessmentLoad error={load.error} retry={load.retry} />}
      </div>
    </>
  )
}

export function Training({ cohort, onSessionExpired }: SessionAware & { cohort: Cohort }) {
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState<Initiative>()
  const [show, setShow] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const request = useCallback((signal: AbortSignal) => institutional.initiatives(cohort.id, page, signal), [cohort.id, page])
  const load = useAssessmentLoad(request, onSessionExpired, cohort.training)
  const topics = useAssessmentLoad(institutional.topics, onSessionExpired, cohort.training)
  if (!cohort.training) return <p className="panel assessment-panel">Training management requires a separate staff permission for this cohort.</p>
  async function save(action: () => Promise<unknown>, message: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      await action()
      setNotice(message)
      setRevision(undefined)
      load.refresh()
    } catch (failure) {
      setError((failure instanceof ApiError ? Object.values(failure.fields).join(' ') : '') || requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="intelligence-stack">
      <section className="panel assessment-panel institution-panel no-print">
        <h2>{revision ? 'Edit training draft' : 'Create training initiative'}</h2>
        {topics.data ? <TrainingForm key={revision?.id ?? 'new'} revision={revision} topics={topics.data} busy={busy} submit={(body) =>
          void save(() => revision ? institutional.update(cohort.id, revision.id, body) : institutional.create(cohort.id, body), revision ? 'Draft updated.' : 'Training draft created.')} />
          : <AssessmentLoad error={topics.error} retry={topics.retry} />}
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        {notice && <SuccessNotice>{notice}</SuccessNotice>}
      </section>
      {load.data ? load.data.length ? (
        <section className="panel assessment-panel institution-panel">
          <h2>Cohort initiatives</h2>
          {load.data.slice(0, 20).map((row) => (
            <article key={row.id} className="intelligence-topic">
              <div className="assessment-section-header"><h3>{row.title}</h3><span className="intelligence-chip">{row.status}</span></div>
              <p>{row.description}</p>
              <p className="assessment-muted">{kinds[row.kind]} · {row.starts} through {row.due} UTC</p>
              <div className="intelligence-toolbar no-print">
                {Object.entries(transitions[row.status]).map(([status, label]) => <button key={status} className="secondary-button"
                  type="button" disabled={busy} onClick={() => void save(() => institutional.status(cohort.id, row.id, status as Exclude<TrainingStatus, 'draft'>), 'Status updated.')}>{label}</button>)}
                {row.status === 'draft' && <button type="button" className="text-link" onClick={() => setRevision(row)}>Edit draft</button>}
                {row.status === 'published' && <button type="button" className="text-link" disabled={busy}
                  onClick={() => void save(() => institutional.assign(cohort.id, row.id), 'Eligible cohort members assigned.')}>Include new members</button>}
                <button type="button" className="text-link" aria-expanded={show === row.id} onClick={() => setShow(show === row.id ? '' : row.id)}>Training report</button>
              </div>
              {show === row.id && <InitiativeReport key={`${row.id}-${row.status}`} cohort={cohort.id} id={row.id} onSessionExpired={onSessionExpired} />}
            </article>
          ))}
          <div className="intelligence-toolbar no-print">
            <button type="button" className="secondary-button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page}</span>
            <button type="button" className="secondary-button" disabled={load.data.length <= 20} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </section>
      ) : <p className="panel assessment-panel">No initiatives in this cohort.</p> : <AssessmentLoad error={load.error} retry={load.retry} />}
    </div>
  )
}

function TrainingForm({ revision, topics, busy, submit }: { revision?: Initiative; topics: { slug: string; name: string }[]; busy: boolean; submit: (config: TrainingConfig) => void }) {
  const [config, set] = useState<TrainingConfig>(revision ? {
    title: revision.title, description: revision.description, topic: revision.topic, kind: revision.kind, difficulty: revision.difficulty,
    starts: revision.starts, due: revision.due, minutes: revision.minutes,
  } : { title: '', description: '', topic: topics[0]?.slug ?? '', kind: 'diagnostic', difficulty: 'easy', starts: today(), due: today(), minutes: 15 })
  function change<K extends keyof TrainingConfig>(key: K, value: TrainingConfig[K]) { set((old) => ({...old, [key]: value})) }
  return (
    <form onSubmit={(event) => { event.preventDefault(); submit(config) }}>
      <fieldset disabled={busy} className="institution-form">
        <legend className="visually-hidden">Initiative settings</legend>
        <label className="assessment-field">Title<input required maxLength={100} value={config.title} onChange={(e) => change('title', e.currentTarget.value)} /></label>
        <label className="assessment-field">Description and learning objective<textarea required maxLength={1500} rows={3} value={config.description} onChange={(e) => change('description', e.currentTarget.value)} /></label>
        <div className="intelligence-toolbar">
          <label className="assessment-field">Topic<select value={config.topic} onChange={(e) => change('topic', e.currentTarget.value)}>
            {topics.map((topic) => <option key={topic.slug} value={topic.slug}>{topic.name}</option>)}
          </select></label>
          <label className="assessment-field">Activity type<select value={config.kind} onChange={(e) => change('kind', e.currentTarget.value as TrainingConfig['kind'])}>
            {Object.entries(kinds).map(([kind, label]) => <option key={kind} value={kind}>{label}</option>)}
          </select></label>
          <label className="assessment-field">Difficulty<select value={config.difficulty} onChange={(e) => change('difficulty', e.currentTarget.value as TrainingConfig['difficulty'])}>
            {['easy', 'medium', 'hard', 'mixed'].map((option) => <option key={option}>{option}</option>)}
          </select></label>
          <label className="assessment-field">Start date<input type="date" required value={config.starts} onChange={(e) => change('starts', e.currentTarget.value)} /></label>
          <label className="assessment-field">Due date<input type="date" required min={config.starts} value={config.due} onChange={(e) => change('due', e.currentTarget.value)} /></label>
          <label className="assessment-field">Estimated minutes<input type="number" min={5} max={480} required value={config.minutes} onChange={(e) => change('minutes', Number(e.currentTarget.value))} /></label>
        </div>
        <button className="primary-button" type="submit">{busy ? 'Saving…' : revision ? 'Save draft changes' : 'Save draft'}</button>
      </fieldset>
    </form>
  )
}

function InitiativeReport({ cohort, id, onSessionExpired }: SessionAware & { cohort: string; id: string }) {
  const request = useCallback((signal: AbortSignal) => institutional.trainingReport(cohort, id, signal), [cohort, id])
  const load = useAssessmentLoad(request, onSessionExpired)
  if (!load.data) return <AssessmentLoad error={load.error} retry={load.retry} />
  const { comparison, participation } = load.data
  return <div className="institution-panel">
    <h4>Training participation</h4>
    {participation.state === 'available' ? <p>{participation.assigned} assigned · {participation.started} assessment starts · {participation.verified} verified · {participation.self_reported} self-reported · {pct(participation.completion_rate)} completed</p>
      : <p>Participation counts withheld to protect small groups.</p>}
    <h4>Before and after</h4>
    {comparison.state === 'descriptive' ? <p>{comparison.sample} paired learners · {comparison.before}% before · {comparison.after}% after · {comparison.questions} distinct questions in each window · Algorithm {comparison.algorithm}</p>
      : <p>Insufficient comparable evidence for a before-and-after analysis.</p>}
    <p className="assessment-muted">Observed changes can reflect many factors. Completion records participation in an activity.</p>
    <div className="intelligence-toolbar no-print">
      <a className="secondary-button" href={institutional.trainingExportUrl(cohort, id)}>Download training CSV</a>
      <button type="button" className="secondary-button" onClick={() => window.print()}>Print training report</button>
    </div>
  </div>
}
