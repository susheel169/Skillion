import { useCallback, useState } from 'react'
import { intelligenceApi } from '../../api/intelligence'
import type { Competency, Overview, Role } from '../../api/intelligence'
import { pageHref } from '../../navigation'
import { AssessmentHeading, AssessmentLoad, dateLabel, requestError, resultHref, titleCase, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { evidenceLabels, intelligenceHref, Methodology, pct, PracticeAction, quantity, ReadinessAtGlance, RecommendationLinks, statusLabels, taskLabels } from './shared'

interface Props extends SessionAware { role?: string; topic?: string }

export function SkillGaps({ role, topic, onSessionExpired }: Props) {
  const roles = useAssessmentLoad(intelligenceApi.roles, onSessionExpired)
  const chosen = roles.data?.roles.find((item) => item.slug === role)?.slug ?? roles.data?.primary_role
  return (
    <>
      <AssessmentHeading title="Skill Gaps" detail="Compare assessment evidence with a career role’s preparation benchmarks.">
        <a className="secondary-button" href={pageHref('career-alignment')}>Compare career roles</a>
      </AssessmentHeading>
      {roles.data && chosen ? (
        <>
          <div className="intelligence-toolbar">
            <label className="assessment-field">Career role
              <select value={chosen} onChange={(event) => { window.location.hash = intelligenceHref('skill-gaps', { role: event.currentTarget.value }) }}>
                {roles.data.roles.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}
              </select>
            </label>
          </div>
          <Workspace key={`${chosen}-${topic ?? ''}`} role={chosen} topic={topic} onSessionExpired={onSessionExpired} />
        </>
      ) : <AssessmentLoad error={roles.error} retry={roles.retry} label="Loading career roles…" />}
    </>
  )
}

function Workspace({ role, topic, onSessionExpired }: Props & { role: string }) {
  const request = useCallback((signal: AbortSignal) => intelligenceApi.summary(role, signal), [role])
  const load = useAssessmentLoad(request, onSessionExpired)
  const [filter, setFilter] = useState('all')
  if (!load.data) return <AssessmentLoad error={load.error} retry={load.retry} label="Loading your assessment evidence…" />
  const { readiness, primary_role } = load.data
  const ordered = [...readiness.competencies].sort((a, b) =>
    +Boolean(b.critical && b.remaining) - +Boolean(a.critical && a.remaining) ||
    (b.priority ?? -1) - (a.priority ?? -1) || b.weight - a.weight,
  )
  const topics = ordered.filter((row) => filter === 'all' ||
    (filter === 'critical' ? row.critical : filter === 'needs-evidence' ? row.remaining > 0 : row.status === filter))

  return (
    <div className="intelligence-stack">
      <section className="panel assessment-panel intelligence-summary">
        <header className="assessment-section-header">
          <div><h2>{readiness.role.title}</h2><p className="assessment-muted">{readiness.role.rationale}</p></div>
          <TargetRole role={readiness.role} primary={primary_role} onUpdated={load.retry} onSessionExpired={onSessionExpired} />
        </header>
        <ReadinessAtGlance data={readiness} />
        {load.data.excluded_attempts > 0 && <p className="assessment-muted">{load.data.excluded_attempts} finalized records were excluded by the evidence integrity checks.</p>}
        <details className="intelligence-details"><summary>How this score was calculated</summary><Methodology data={readiness} /></details>
      </section>

      <section className="panel assessment-panel intelligence-topics" aria-labelledby="competency-heading">
        <header className="assessment-section-header">
          <div><h2 id="competency-heading">Competency comparison</h2><p className="assessment-muted">Current proficiency and target on a 0–100 scale. Profile skills are self-reported and separate from this assessment evidence.</p></div>
          <label className="assessment-field">Filter topics
            <select value={filter} onChange={(event) => setFilter(event.currentTarget.value)}>
              <option value="all">All topics</option><option value="critical">Critical topics</option><option value="needs-evidence">Needs evidence</option>
              <option value="significant_improvement">Significant gaps</option><option value="improvement">Improvement recommended</option>
              <option value="benchmark_met">Benchmarks met</option>
            </select>
          </label>
        </header>
        {topics.map((row) => <CompetencyRow key={row.topic.topic} row={row} focused={topic === row.topic.topic} onSessionExpired={onSessionExpired} />)}
        {!topics.length && <p className="assessment-muted">No topics match this filter.</p>}
      </section>
      <Unmeasured role={readiness.role} />
      <Suggestions data={load.data} onSessionExpired={onSessionExpired} />
    </div>
  )
}

export function TargetRole({ role, primary, onUpdated, onSessionExpired }: SessionAware & { role: Role; primary: string; onUpdated: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function choose() {
    setBusy(true)
    setError('')
    try {
      await intelligenceApi.target(role.slug)
      onUpdated()
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }
  return role.slug === primary ? <span className="intelligence-chip">Primary target</span> : (
    <div>
      <button type="button" disabled={busy} className="secondary-button" onClick={choose}>{busy ? 'Saving…' : 'Set as primary target'}</button>
      {error && <p role="alert" className="form-notice notice-error">{error}</p>}
    </div>
  )
}

function CompetencyRow({ row, focused, onSessionExpired }: SessionAware & { row: Competency; focused: boolean }) {
  const [open, setOpen] = useState(focused)
  const topic = row.topic
  const line = topic.proficiency === null ? 'No proficiency estimate' : `${pct(topic.proficiency)} current`
  return (
    <article className="intelligence-topic">
      <div className="intelligence-topic-header">
        <h3>{topic.label}</h3>
        <span className={`intelligence-chip ${row.status}`}>{statusLabels[row.status]}</span>
      </div>
      <p className="assessment-muted">{row.critical ? 'Critical' : row.core ? 'Core' : 'Supporting'} · {pct(row.weight * 100)} role weight · {evidenceLabels[topic.sufficiency]}</p>
      <figure className="competency-figure">
        <figcaption><strong>{line}</strong><span>{pct(row.target)} target</span></figcaption>
        <div className="competency-track" aria-hidden="true">
          {topic.proficiency !== null && <span className="competency-fill" style={{ width: `${topic.proficiency}%` }} />}
          <span className="competency-target" style={{ left: `${row.target}%` }} />
        </div>
      </figure>
      <p className="assessment-muted">
        {row.remaining ? `Collect ${row.remaining} more distinct questions before judging the gap.`
          : `Gap ${quantity(row.gap)} points · Priority ${row.priority === null ? '—' : pct(row.priority * 100)} of role weight`}
      </p>
      <details className="intelligence-details" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>Evidence and next action for {topic.label}</summary>
        {open && <EvidenceDetail key={topic.topic} topic={topic.topic} onSessionExpired={onSessionExpired} />}
      </details>
    </article>
  )
}

function EvidenceDetail({ topic, onSessionExpired }: SessionAware & { topic: string }) {
  const request = useCallback((signal: AbortSignal) => intelligenceApi.topic(topic, signal), [topic])
  const recommend = useCallback((signal: AbortSignal) => intelligenceApi.adaptive(topic, signal), [topic])
  const evidence = useAssessmentLoad(request, onSessionExpired)
  const adaptive = useAssessmentLoad(recommend, onSessionExpired)
  const sample = evidence.data?.estimate
  return (
    <div className="intelligence-method">
      {sample ? (
        <>
          <p>{sample.counts.total} distinct questions · {sample.counts.correct} correct · {sample.counts.incorrect} incorrect · {sample.counts.unanswered} unanswered</p>
          <p>{sample.practice} practice · {sample.timed} timed · {sample.standalone} standalone · {sample.recruitment} recruitment</p>
          <p>{sample.repeated_exposures} repeated exposures · {sample.improved} improved and {sample.declined} declined from first to latest in the evidence window.</p>
          <p>{sample.latest_at ? `Latest evidence ${dateLabel(sample.latest_at)} (${sample.recency}). Difficulty coverage ${sample.difficulty_diversity} of 3 levels.` : 'A finalized assessment can establish a first estimate.'}</p>
          {sample.quality_notes.map((note) => <p className="assessment-muted" key={note}>{note}</p>)}
          <ul className="intelligence-evidence-list">
            {Object.entries(sample.difficulties).map(([level, count]) => (
              <li key={level}>{titleCase(level)} · {count.total} distinct · {count.correct} correct, {count.incorrect} incorrect, {count.unanswered} unanswered</li>
            ))}
          </ul>
          <h4>Recent topic assessments</h4>
          {evidence.data?.history.length ? <ul className="intelligence-evidence-list">{evidence.data.history.map((item) => (
            <li key={item.attempt_id}>{dateLabel(item.completed_at)} · {item.source} {item.mode} · {item.counts.correct}/{item.counts.total} correct
              {item.source === 'standalone' && <> · <a className="text-link" href={resultHref(item.attempt_id)}>View results</a></>}
            </li>
          ))}</ul> : <p className="assessment-muted">No finalized evidence for this topic in the current window.</p>}
        </>
      ) : <AssessmentLoad error={evidence.error} retry={evidence.retry} label="Loading topic evidence…" />}
      {adaptive.data ? (
        <>
          <h4>{taskLabels[adaptive.data.kind]}</h4>
          <p>{adaptive.data.reason}</p>
          <RecommendationLinks row={adaptive.data} />
          <PracticeAction row={adaptive.data} onSessionExpired={onSessionExpired} />
        </>
      ) : <AssessmentLoad error={adaptive.error} retry={adaptive.retry} label="Loading the next practice option…" />}
    </div>
  )
}

export function Unmeasured({ role }: { role: Role }) {
  return (
    <section className="panel assessment-panel">
      <h2>Not measurable by the current platform</h2>
      <ul className="intelligence-evidence-list">{role.unmeasured.map((item) => <li key={item}>{item}</li>)}</ul>
    </section>
  )
}

function Suggestions({ data, onSessionExpired }: SessionAware & { data: Overview }) {
  return (
    <section className="panel assessment-panel">
      <h2>Recommended next steps</h2>
      <ol className="intelligence-recommendations">
        {data.suggestions.map((row) => (
          <li key={row.topic}>
            <strong>{row.label} · {taskLabels[row.kind]}</strong>
            <p>{row.reason}</p>
            {row.kind === 'concept_revision' && row.resource && <p>{row.resource.summary} {row.resource.exercise}</p>}
            <RecommendationLinks row={row} />
            <PracticeAction row={row} onSessionExpired={onSessionExpired} />
          </li>
        ))}
      </ol>
    </section>
  )
}
