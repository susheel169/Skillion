import { ArrowRight } from 'lucide-react'
import { useRef, useState } from 'react'
import type { CompetencyStatus, Readiness, Recommendation, TaskKind, TopicEvidence } from '../../api/intelligence'
import { intelligenceApi } from '../../api/intelligence'
import { pageHref } from '../../navigation'
import { attemptHref, requestError, resultHref } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { simulationHref } from '../recruitment/shared'

export const insufficient = 'Insufficient evidence to calculate readiness'
export const statusLabels: Record<CompetencyStatus, string> = {
  benchmark_met: 'Benchmark met', improvement: 'Improvement recommended',
  significant_improvement: 'Significant improvement required',
  insufficient: 'Insufficient evidence', not_assessed: 'Not assessed',
}
export const evidenceLabels: Record<TopicEvidence['sufficiency'], string> = {
  none: 'No evidence', limited: 'Limited evidence', moderate: 'Moderate evidence', stronger: 'Stronger evidence',
}
export const taskLabels: Record<TaskKind, string> = {
  diagnostic: 'Diagnostic assessment', concept_revision: 'Concept revision', targeted_practice: 'Targeted practice',
  timed_practice: 'Timed practice', recruitment_prep: 'Recruitment preparation', interview_practice: 'Written interview practice',
  review_errors: 'Review incorrect answers',
}

const format = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
export function quantity(value: number | null) {
  return value === null ? '—' : format.format(value)
}
export function pct(value: number | null) {
  return value === null ? '—' : `${quantity(value)}%`
}
export function intelligenceHref(page: string, params: Record<string, string>) {
  return `${pageHref(page)}?${new URLSearchParams(params)}`
}
export function showAttempt(id: string, closed: boolean) {
  window.location.hash = closed ? resultHref(id) : attemptHref(id)
}
export function RecommendationLinks({ row }: { row: Recommendation }) {
  const review = row.review
  const reviewHref = review && (review.simulation_id && review.round_position
    ? simulationHref(review.simulation_id, 'objective-review', review.round_position)
    : resultHref(review.attempt_id))
  return (
    <div className="intelligence-links">
      {reviewHref && <a className="text-link" href={reviewHref}>Review finalized answers</a>}
      {row.simulation_template && <a className="text-link" href={intelligenceHref('mock-rounds', { template: row.simulation_template })}>Open matched simulation</a>}
      {row.kind === 'concept_revision' && row.practice && <a className="text-link"
        href={intelligenceHref('assessments', { topic: row.practice.topic, difficulty: row.practice.difficulty })}>Open optional practice</a>}
      {row.resource?.url && <a className="text-link" href={row.resource.url} target="_blank" rel="noopener noreferrer">{row.resource.title}</a>}
    </div>
  )
}

export function PracticeAction({ row, onSessionExpired }: SessionAware & { row: Recommendation }) {
  const key = useRef<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const spec = row.practice
  if (!spec) return null
  async function start() {
    if (!spec || busy) return
    setBusy(true)
    setError('')
    try {
      key.current ??= crypto.randomUUID()
      const attempt = await intelligenceApi.start(spec, key.current)
      showAttempt(attempt.id, attempt.completed_at !== null)
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="intelligence-action">
      <span className="assessment-muted">{spec.count} questions · {spec.difficulty} · {spec.mode} · {row.unseen ?? 'Unknown'} unseen eligible</span>
      <button className="secondary-button" type="button" disabled={busy} onClick={start}>
        {busy ? 'Opening practice…' : 'Start adaptive practice'} <ArrowRight size={16} aria-hidden="true" />
      </button>
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
    </div>
  )
}

export function ReadinessAtGlance({ data }: { data: Readiness }) {
  const missing = data.competencies.filter((row) => data.missing_critical.includes(row.topic.topic))
  return (
    <>
      {data.index === null ? <h2 className="intelligence-no-index">{insufficient}</h2>
        : <div className="intelligence-index"><strong>{quantity(data.index)}</strong><span> / 100</span><p>{data.band}</p></div>}
      <div className="intelligence-coverage">
        <label>Evidence coverage <strong>{pct(data.coverage)}</strong><progress max={100} value={data.coverage} /></label>
        <p>{data.eligible_questions} contributing distinct questions · Minimum {data.minimum_role_questions}.</p>
      </div>
      {data.gates.length > 0 && (
        <ul className="intelligence-evidence-list">
          {data.gates.includes('coverage') && <li>At least {pct(data.minimum_coverage)} weighted evidence coverage is required.</li>}
          {data.gates.includes('distinct_questions') && <li>Collect {data.minimum_role_questions - data.eligible_questions} more contributing questions.</li>}
          {missing.length > 0 && <li>Critical topics still needing evidence: {missing.map((row) => `${row.topic.label} (${row.remaining} more)`).join(', ')}.</li>}
        </ul>
      )}
      <p className="assessment-muted">Internal preparation benchmarks for assessed topics only. Coverage of workplace skills and employer decisions is outside the index.</p>
    </>
  )
}

export function Methodology({ data }: { data: Readiness }) {
  const weights = data.difficulty_weights
  return (
    <div className="intelligence-method">
      <p>Within {data.window_days} days, the latest valid response per question counts once. Correct responses contribute 1. Incorrect and finalized unanswered responses contribute 0. Repetition can change the latest response, while the distinct evidence count stays the same.</p>
      <p><strong>Topic proficiency</strong> = 100 × weighted correctness ÷ total question weight. Difficulty weights are {weights.easy}, {weights.medium}, and {weights.hard}. Recency weight is 2<sup>−age ÷ {data.half_life_days}</sup>.</p>
      <p><strong>Attainment</strong> = the smaller of proficiency ÷ target and 1. <strong>Readiness</strong> = 100 × summed weighted attainment ÷ eligible role weight. Coverage is the share of total role weight with enough evidence.</p>
      <p>Algorithm {data.algorithm_version} · Role v{data.role.version} · Calculated <time dateTime={data.calculated_at}>{new Date(data.calculated_at).toLocaleString('en-IN')}</time></p>
      <div className="intelligence-table-scroll" tabIndex={0} role="region" aria-label="Per-topic scoring contributions">
        <table className="intelligence-table">
          <thead><tr><th scope="col">Topic</th><th scope="col">Distinct / needed</th><th scope="col">Proficiency</th><th scope="col">Target</th><th scope="col">Role weight</th><th scope="col">Attainment</th><th scope="col">Index points*</th></tr></thead>
          <tbody>{data.competencies.map((row) => <tr key={row.topic.topic}>
            <th scope="row">{row.topic.label}</th><td>{row.topic.counts.total} / {row.minimum_questions}</td>
            <td>{pct(row.topic.proficiency)}</td><td>{pct(row.target)}</td><td>{pct(row.weight * 100)}</td>
            <td>{row.attainment === null ? '—' : pct(row.attainment * 100)}</td><td>{quantity(row.contribution)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className="assessment-muted">* Index points show eligible topic contributions. A readiness result is published only when all evidence requirements are met. Evidence labels and preparation bands use configurable engineering thresholds.</p>
    </div>
  )
}
