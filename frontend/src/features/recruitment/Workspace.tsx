import { ArrowLeft, ArrowRight, BriefcaseBusiness, ClipboardList, Clock3, LockKeyhole, RotateCcw } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { isTerminal, recruitmentApi, statusLabel, statuses } from '../../api/recruitment'
import type { RoundConfig, Simulation, SimulationStatus, Template } from '../../api/recruitment'
import { AssessmentHeading, AssessmentLoad, titleCase, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { recruitmentHistory, recruitmentHome, simulationHref, SimulationList, StatusLabel, topicLabel, useRecruitmentAction } from './shared'

export function RecruitmentCatalog({ onSessionExpired, templateSlug = null }: SessionAware & { templateSlug?: string | null }) {
  const load = useAssessmentLoad(recruitmentApi.templates, onSessionExpired)
  const [selected, setSelected] = useState<string | null>(templateSlug)
  const template = load.data?.find((item) => item.slug === selected)

  function preview(slug: string) {
    setSelected(slug)
    requestAnimationFrame(() => document.getElementById('template-heading')?.focus())
  }
  return (
    <>
      <AssessmentHeading title="Mock recruitment" detail="Practise a complete entry-level recruitment process using simulated criteria.">
        <a href={recruitmentHistory} className="secondary-button"><ClipboardList size={17} aria-hidden="true" /> Recruitment history</a>
      </AssessmentHeading>
      {!load.data ? <AssessmentLoad {...load} label="Loading simulations…" /> : (
        <>
          {load.data.length === 0 && <p className="form-notice notice-error">The recruitment catalogue is empty. Seed the recruitment templates on the backend.</p>}
          <div className="simulation-catalog">
            {load.data.map((item) => (
              <button key={item.slug} type="button" className="panel simulation-card"
                onClick={() => preview(item.slug)} aria-pressed={selected === item.slug} aria-controls="template-preview">
                <span className="metric-icon violet"><BriefcaseBusiness size={18} aria-hidden="true" /></span>
                <strong>{item.title}</strong>
                <span className="template-description">{item.role} · {titleCase(item.difficulty)}</span>
                <span className="template-rounds">{item.rounds.map((round) => <span key={round.kind}>{titleCase(round.kind)}</span>)}</span>
                <span className="template-time"><Clock3 size={14} aria-hidden="true" />{item.rounds.length} rounds · {item.rounds.reduce((total, round) => total + round.minutes, 0)} min</span>
              </button>
            ))}
          </div>
          <div id="template-preview">
            {template && <TemplatePreview key={template.slug} template={template} onSessionExpired={onSessionExpired} />}
          </div>
        </>
      )}
    </>
  )
}

function TemplatePreview({ template, onSessionExpired }: SessionAware & { template: Template }) {
  const requestId = useRef<string | null>(null)
  const { act, busy, error } = useRecruitmentAction(onSessionExpired)

  function start() {
    void act(async () => {
      requestId.current ??= crypto.randomUUID()
      const created = await recruitmentApi.create(template.slug, requestId.current)
      window.location.hash = simulationHref(created.id)
    })
  }

  return (
    <section className="panel assessment-panel recruitment-stack" aria-labelledby="template-heading">
      <div>
        <h2 id="template-heading" tabIndex={-1}>{template.title}</h2>
        <p className="assessment-muted section-note">{template.description}</p>
        <p className="assessment-muted section-note"><strong>Target role</strong> {template.role}</p>
        <p className="assessment-muted section-note"><strong>Required technical topics</strong> {template.technical_topics.map(topicLabel).join(', ')}</p>
      </div>
      <p className="simulation-note">The qualification cutoffs are simulated for practice. Actual employer criteria vary.</p>
      <ol className="round-list">
        {template.rounds.map((round) => <RoundCard key={round.kind} config={round} />)}
      </ol>
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
      <button type="button" className="primary-button recruitment-start" disabled={busy} onClick={start}>
        {busy ? 'Creating simulation…' : 'Create simulation'} <ArrowRight size={16} aria-hidden="true" />
      </button>
    </section>
  )
}

function RoundCard({ config, children, state }: { config: RoundConfig; children?: React.ReactNode; state?: string }) {
  return (
    <li className={state ? `round-state-${state}` : undefined}>
      <div className="assessment-section-header">
        <h3>{config.title}</h3>
        <span className="assessment-muted">{config.count} {config.kind === 'interview' ? 'prompts' : 'questions'} · {config.minutes} min</span>
      </div>
      <p className="assessment-muted">{config.cutoff === null ? 'Guided self-review without a qualification cutoff.' : `Simulated cutoff ${config.cutoff}%`}</p>
      <details className="round-details">
        <summary>Evaluation criteria and coverage</summary>
        <p>{config.criteria}</p>
        {config.allocations.length > 0
          ? <ul>{config.allocations.map((cell) => <li key={`${cell.topic}-${cell.difficulty}`}>{topicLabel(cell.topic)} · {titleCase(cell.difficulty)} · {cell.count}</li>)}</ul>
          : <p>{config.interview_categories.map(titleCase).join(', ')}</p>}
      </details>
      {children}
    </li>
  )
}

export function SimulationPage({ id, onSessionExpired }: SessionAware & { id: string }) {
  const request = useCallback((signal: AbortSignal) => recruitmentApi.simulation(id, signal), [id])
  const load = useAssessmentLoad(request, onSessionExpired)
  return load.data
    ? <SimulationContent initial={load.data} onSessionExpired={onSessionExpired} />
    : <AssessmentLoad {...load} label="Opening simulation…" />
}

function SimulationContent({ initial, onSessionExpired }: SessionAware & { initial: Simulation }) {
  const [item, setItem] = useState(initial)
  const { act, busy, error } = useRecruitmentAction(onSessionExpired)
  const confirm = useRef<HTMLDialogElement>(null)
  const [closing, setClosing] = useState<'abandon' | 'restart'>('abandon')
  const terminal = isTerminal(item.status)

  function start(position: number) {
    void act(async () => {
      const next = await recruitmentApi.startRound(item.id, position)
      if (isTerminal(next.status)) setItem(next)
      else window.location.hash = simulationHref(item.id, position === 3 ? 'interview' : 'objective', position)
    })
  }

  function closeSimulation() {
    confirm.current?.close()
    void act(async () => {
      if (closing === 'restart') {
        const next = await recruitmentApi.restart(item.id)
        window.location.hash = simulationHref(next.id)
      } else setItem(await recruitmentApi.abandon(item.id))
    })
  }

  function ask(action: typeof closing) {
    setClosing(action)
    confirm.current?.showModal()
  }

  return (
    <>
      <AssessmentHeading title={item.title} detail={item.role}>
        <a href={recruitmentHistory} className="secondary-button">Recruitment history</a>
      </AssessmentHeading>
      <section className="panel assessment-panel recruitment-stack">
        <div className="assessment-section-header"><h2>Round progression</h2><StatusLabel status={item.status} /></div>
        <p className="simulation-note">Each screening round uses a simulated cutoff. Written interview self-review is practised separately.</p>
        <ol className="round-list">
          {item.template.rounds.map((config, index) => {
            const position = index + 1
            const existing = item.rounds.find((round) => round.position === position)
            const canStart = !terminal && !existing && position === item.attempted + 1 &&
              (item.status === 'not_started' || item.status === 'qualified')
            const isInterview = position === 3
            const state = existing?.cancelled ? 'cancelled' : existing?.finished_at
              ? (isInterview || existing.qualified ? 'closed' : 'eliminated')
              : existing || canStart ? 'available' : 'locked'
            return (
              <RoundCard key={config.kind} config={config} state={state}>
                <div className="round-actions">
                  {existing?.cancelled ? <span className="assessment-muted">Round abandoned</span> : (
                    existing?.finished_at ? (
                      <>
                        <strong>{isInterview
                          ? (item.status === 'awaiting_self_review' ? 'Responses submitted' : 'Writing finished')
                          : `${existing.score}% · ${existing.qualified ? 'Qualified' : 'Eliminated'}`}</strong>
                        <a className="text-link" href={simulationHref(item.id, isInterview ? 'interview' : 'objective-review', position)}>
                          {isInterview ? 'Open interview review' : 'Review objective answers'}
                        </a>
                      </>
                    ) : existing ? (
                      <a className="primary-button" href={simulationHref(item.id, isInterview ? 'interview' : 'objective', position)}>Resume round</a>
                    ) : canStart ? (
                      <button className="primary-button" type="button" disabled={busy} onClick={() => start(position)}>Start round {position}</button>
                    ) : <span className="assessment-muted step-lock"><LockKeyhole size={13} aria-hidden="true" />{terminal ? 'Round not reached' : 'Locked'}</span>
                  )}
                </div>
              </RoundCard>
            )
          })}
        </ol>
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        <div className="question-tools">
          {terminal
            ? <a className="primary-button" href={simulationHref(item.id, 'report')}>View final report</a>
            : <button type="button" className="secondary-button" onClick={() => ask('abandon')} disabled={busy}>Abandon simulation</button>}
          <button type="button" className="secondary-button" disabled={busy} onClick={() => ask('restart')}>
            <RotateCcw size={16} aria-hidden="true" /> Restart simulation
          </button>
        </div>
      </section>
      <dialog ref={confirm} className="readiness-dialog" aria-labelledby="close-simulation-heading">
        <h2 id="close-simulation-heading">{closing === 'restart' ? 'Restart this simulation?' : 'Abandon this simulation?'}</h2>
        <p>{closing === 'restart' ? 'A new attempt will appear in history. This run will keep its results and will close if it is still open.' : 'This run will close, and any completed rounds will remain in history.'}</p>
        <div className="question-tools">
          <form method="dialog"><button className="secondary-button" type="submit">Cancel</button></form>
          <button type="button" className="primary-button" onClick={closeSimulation}>Confirm {closing}</button>
        </div>
      </dialog>
    </>
  )
}

export function RecruitmentHistory({ onSessionExpired }: SessionAware) {
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [input, setInput] = useState('')
  const [status, setStatus] = useState<SimulationStatus | ''>('')
  const request = useCallback((signal: AbortSignal) => {
    const query = new URLSearchParams({ page: String(page), search })
    if (status) query.set('status', status)
    return recruitmentApi.history(query, signal)
  }, [page, search, status])
  const load = useAssessmentLoad(request, onSessionExpired)
  const data = load.data
  const pages = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1

  function searchHistory(event: FormEvent) {
    event.preventDefault()
    setSearch(input.trim())
    setPage(1)
  }

  return (
    <>
      <AssessmentHeading title="Recruitment history" detail="Review, resume, or repeat your mock recruitment simulations.">
        <a className="secondary-button" href={recruitmentHome}><ArrowLeft size={16} aria-hidden="true" /> Start another simulation</a>
      </AssessmentHeading>
      <section className="panel assessment-panel recruitment-stack">
        <form className="recruitment-filters" onSubmit={searchHistory}>
          <div className="assessment-field">
            <label htmlFor="recruitment-search">Search by template or role</label>
            <input id="recruitment-search" type="search" value={input} maxLength={100} onChange={(event) => setInput(event.target.value)} />
          </div>
          <div className="assessment-field">
            <label htmlFor="recruitment-status">Status</label>
            <select id="recruitment-status" value={status} onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1) }}>
              <option value="">All statuses</option>
              {statuses.map((status) => <option key={status} value={status}>{statusLabel[status]}</option>)}
            </select>
          </div>
          <button className="secondary-button" type="submit">Search</button>
        </form>
        {!data || load.error ? <AssessmentLoad {...load} label="Loading recruitment history…" /> : (
          <>
            <SimulationList entries={data.entries} />
            <div className="history-pagination">
              <p className="assessment-muted" role="status">{data.count} simulations · Page {data.page} of {pages}</p>
              <div className="question-tools">
                <button className="secondary-button" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
                <button className="secondary-button" type="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  )
}
