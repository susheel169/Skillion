import { ArrowRight, BookOpen, Calculator, ClipboardList, CodeXml, ListChecks, Timer } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent } from 'react'
import { assessmentApi } from '../../api/assessments'
import type { Catalog, Category, DifficultyFilter, Mode, QuestionCount } from '../../api/assessments'
import { EmptyState } from '../../components/ui/primitives'
import { pageHref } from '../../navigation'
import {
  AssessmentHeading, AssessmentLoad, attemptHref, counts, difficulties, duration,
  requestError, titleCase, useAssessmentLoad,
} from './shared'
import type { SessionAware } from './shared'

interface BuilderProps extends SessionAware {
  practiceTopic?: string
  practiceDifficulty?: string
}

export function AssessmentBuilder({ onSessionExpired, practiceTopic, practiceDifficulty }: BuilderProps) {
  const { data, error, retry } = useAssessmentLoad(assessmentApi.catalog, onSessionExpired)
  return (
    <>
      <AssessmentHeading title="Assessments" detail="Practise aptitude and technical questions or take a timed assessment.">
        <a className="secondary-button" href={pageHref('assessment-history')}>
          <ClipboardList size={17} aria-hidden="true" /> Assessment history
        </a>
      </AssessmentHeading>
      {data
        ? <BuilderForm catalog={data} practiceTopic={practiceTopic} practiceDifficulty={practiceDifficulty} onSessionExpired={onSessionExpired} />
        : <AssessmentLoad error={error} retry={retry} />}
    </>
  )
}

function BuilderForm({ catalog, practiceTopic, practiceDifficulty, onSessionExpired }: BuilderProps & { catalog: Catalog }) {
  const suggested = catalog.topics.find((item) => item.slug === practiceTopic)
  const [category, setCategory] = useState<Category>(suggested?.category ?? 'aptitude')
  const [topic, setTopic] = useState(suggested?.slug ?? '')
  const initialLevel = difficulties.find((value) => value === practiceDifficulty) ?? 'mixed'
  const [difficulty, setDifficulty] = useState<DifficultyFilter>(initialLevel)
  const [requestedCount, setRequestedCount] = useState<QuestionCount>(10)
  const [mode, setMode] = useState<Mode>('practice')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const topics = catalog.topics.filter((item) => item.category === category)
  const availability = (level: DifficultyFilter) => topics
    .filter((item) => !topic || item.slug === topic)
    .reduce((sum, item) => sum + (level === 'mixed'
      ? difficulties.reduce((total, key) => total + item.counts[key], 0)
      : item.counts[level]), 0)
  const available = availability(difficulty)
  const supported = counts.filter((count) => count <= available)
  const chosen = supported.includes(requestedCount) ? requestedCount : (supported[0] ?? 10)
  const canStart = supported.length > 0 && !busy

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canStart) return
    setBusy(true)
    setError('')
    try {
      const attempt = await assessmentApi.start({
        category, topic: topic || null, difficulty, question_count: chosen, mode,
      })
      window.location.hash = attemptHref(attempt.id)
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="assessment-config-layout">
      <form className="panel assessment-panel builder-form" onSubmit={start} aria-busy={busy}>
        <div className="builder-heading"><span className="metric-icon"><ClipboardList size={19} aria-hidden="true" /></span>
          <div><h2>Configure your assessment</h2><p className="assessment-muted">Choose what to practise and how to use the time.</p></div></div>
        <fieldset className="form-fields builder-fields" disabled={busy}>
          <legend className="visually-hidden">Assessment settings</legend>
          <div className="assessment-field">
            <span id="category-label">Category</span>
            <div className="assessment-choice-grid" role="group" aria-labelledby="category-label">
              {([['aptitude', Calculator], ['technical', CodeXml]] as const).map(([key, Icon]) => (
                <button
                  key={key} type="button" aria-pressed={category === key}
                  aria-label={titleCase(key)} className="assessment-choice category-choice" onClick={() => { setCategory(key); setTopic(''); setError('') }}
                >
                  <span className={`metric-icon ${key === 'technical' ? 'blue' : ''}`}><Icon size={20} aria-hidden="true" /></span>
                  <span><strong>{titleCase(key)}</strong><small>{key === 'aptitude' ? 'Reasoning and interpretation' : 'Programming and CS concepts'}</small></span>
                </button>
              ))}
            </div>
          </div>
          <div className="assessment-choice-grid">
            <div className="assessment-field">
              <label htmlFor="assessment-topic">Topic</label>
              <select id="assessment-topic" value={topic} onChange={(event) => setTopic(event.currentTarget.value)}>
                <option value="">All topics</option>
                {topics.map((item) => <option key={item.slug} value={item.slug}>{item.name}</option>)}
              </select>
            </div>
            <div className="assessment-field">
              <label htmlFor="assessment-difficulty">Difficulty</label>
              <select id="assessment-difficulty" value={difficulty} onChange={(event) => setDifficulty(event.currentTarget.value as DifficultyFilter)}>
                <option value="mixed">Mixed levels</option>
                {difficulties.map((level) => (
                  <option key={level} value={level} disabled={availability(level) < 10 && difficulty !== level}>
                    {titleCase(level)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="assessment-field">
            <span id="count-label">Number of questions</span>
            <div className="assessment-counts" role="group" aria-labelledby="count-label">
              {counts.map((count) => (
                <button
                  key={count} type="button" className="assessment-choice"
                  aria-pressed={available >= count && chosen === count}
                  disabled={count > available} onClick={() => setRequestedCount(count)}
                >{count} questions</button>
              ))}
            </div>
            <p className="assessment-muted" role="status">
              {available} eligible questions{available < 10 ? ' · Choose a broader selection to start.' : ''}
            </p>
          </div>
          <div className="assessment-field">
            <span id="mode-label">Mode</span>
            <div className="assessment-choice-grid" role="group" aria-labelledby="mode-label">
              <button className="assessment-choice" type="button" aria-pressed={mode === 'practice'} onClick={() => setMode('practice')}>
                <BookOpen size={19} aria-hidden="true" /> Practice
              </button>
              <button className="assessment-choice" type="button" aria-pressed={mode === 'timed'} onClick={() => setMode('timed')}>
                <Timer size={19} aria-hidden="true" /> Timed
              </button>
            </div>
            <p className="assessment-muted">
              {mode === 'timed'
                ? `${duration(chosen * catalog.seconds_per_question)} total. Submitted automatically at the deadline.`
                : 'Take your time. Answers and explanations appear after you submit.'}
            </p>
          </div>
        </fieldset>
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        <button type="submit" className="primary-button" disabled={!canStart}>
          {busy ? 'Starting…' : 'Start assessment'} <ArrowRight size={16} aria-hidden="true" />
        </button>
      </form>

      <aside className="assessment-builder-aside">
      <section className="panel assessment-panel builder-summary" aria-labelledby="assessment-summary-heading">
        <div className="builder-heading"><span className="metric-icon blue"><ListChecks size={18} aria-hidden="true" /></span><h2 id="assessment-summary-heading">Session summary</h2></div>
        <dl>
          <div><dt>Focus</dt><dd>{topics.find((item) => item.slug === topic)?.name ?? `${titleCase(category)} topics`}</dd></div>
          <div><dt>Difficulty</dt><dd>{difficulty === 'mixed' ? 'Mixed levels' : titleCase(difficulty)}</dd></div>
          <div><dt>Questions</dt><dd>{canStart || supported.length > 0 ? chosen : 'Unavailable'}</dd></div>
          <div><dt>Time limit</dt><dd>{mode === 'timed' ? duration(chosen * catalog.seconds_per_question) : 'Untimed practice'}</dd></div>
        </dl>
      </section>
      <section className="panel assessment-panel" aria-labelledby="active-attempts-heading">
        <h2 id="active-attempts-heading">In progress</h2>
        {catalog.active.length === 0
          ? <EmptyState title="No unfinished assessments" detail="A saved assessment appears here while it is open." />
          : (
            <ul className="assessment-list">
              {catalog.active.map((attempt) => (
                <li key={attempt.id}>
                  <div><strong>{attempt.title}</strong><p>{titleCase(attempt.mode)}</p></div>
                  <a className="text-link" href={attemptHref(attempt.id)}>Resume <ArrowRight size={15} aria-hidden="true" /></a>
                </li>
              ))}
            </ul>
          )}
      </section>
      </aside>
    </div>
  )
}
