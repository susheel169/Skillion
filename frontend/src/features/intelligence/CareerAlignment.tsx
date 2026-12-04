import { Compass } from 'lucide-react'
import { useState } from 'react'
import { intelligenceApi } from '../../api/intelligence'
import type { Alignment } from '../../api/intelligence'
import { AssessmentHeading, AssessmentLoad, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { TargetRole } from './SkillGaps'
import { insufficient, intelligenceHref, pct, quantity, taskLabels } from './shared'

export function CareerAlignment({ onSessionExpired }: SessionAware) {
  const load = useAssessmentLoad(intelligenceApi.compare, onSessionExpired)
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  const primary = load.data?.primary_role ?? ''
  const roles = load.data?.roles ?? []
  const first = roles.find(({ readiness }) => readiness.role.slug === (left || primary))
  const second = roles.find(({ readiness }) => readiness.role.slug === right) ?? roles.find((row) => row !== first)
  function changeLeft(value: string) {
    if (value === second?.readiness.role.slug) setRight(first?.readiness.role.slug ?? '')
    setLeft(value)
  }
  function changeRight(value: string) {
    if (value === first?.readiness.role.slug) setLeft(second?.readiness.role.slug ?? '')
    setRight(value)
  }
  return (
    <>
      <AssessmentHeading title="Career Alignment" detail="Compare preparation against the competencies Skillion assesses for six career roles." />
      {!load.data ? <AssessmentLoad error={load.error} retry={load.retry} label="Loading role comparisons…" /> : (
        <div className="intelligence-stack">
          <section className="panel assessment-panel">
            <h2>Compare two roles</h2>
            <p className="assessment-muted">Scores use internal preparation benchmarks. MCQ results cover part of each role’s work.</p>
            <div className="intelligence-compare">
              {[{ item: first, label: 'First role', change: changeLeft }, { item: second, label: 'Second role', change: changeRight }]
                .map(({ item, label, change }) => (
                  <div key={label} className="intelligence-compare-slot">
                    <label className="assessment-field">{label}
                      <select value={item?.readiness.role.slug ?? ''} onChange={(event) => change(event.currentTarget.value)}>
                        {roles.map(({ readiness }) => <option key={readiness.role.slug} value={readiness.role.slug}>{readiness.role.title}</option>)}
                      </select>
                    </label>
                    {item && <AlignmentCard row={item} primary={primary} onUpdated={load.retry} onSessionExpired={onSessionExpired} />}
                  </div>
                ))}
            </div>
          </section>
          {([{ title: 'Sufficient evidence', scored: true }, { title: 'More evidence needed', scored: false }]).map(({ title, scored }) => {
            const group = roles.filter(({ readiness }) => (readiness.index !== null) === scored)
            return (
              <section key={title} aria-label={title}>
                <h2 className="intelligence-subheading">{title}</h2>
                {group.length ? <div className="intelligence-role-grid">{group.map((row) => (
                  <div className="panel assessment-panel" key={row.readiness.role.slug}>
                    <AlignmentCard row={row} primary={primary} onUpdated={load.retry} onSessionExpired={onSessionExpired} />
                  </div>
                ))}</div> : <p className="assessment-muted">No roles in this group yet.</p>}
              </section>
            )
          })}
        </div>
      )}
    </>
  )
}

function AlignmentCard({ row, primary, onUpdated, onSessionExpired }: SessionAware & { row: Alignment; primary: string; onUpdated: () => void }) {
  const { readiness: data, suggestions } = row
  const strengths = data.competencies.filter((item) => item.eligible && item.status === 'benchmark_met').sort((a, b) => b.weight - a.weight)
  const gaps = data.competencies.filter((item) => (item.priority ?? 0) > 0).sort((a, b) => (b.priority ?? 0) - (a.priority ?? 0))
  return (
    <article className="intelligence-alignment">
      <div className="role-card-heading"><span className="metric-icon"><Compass size={18} aria-hidden="true" /></span><h3>{data.role.title}</h3></div>
      <p className="role-score"><strong>{data.index === null ? insufficient : `${quantity(data.index)} / 100`}</strong></p>
      <div className="role-coverage"><p className="assessment-muted">Evidence coverage {pct(data.coverage)}{data.band ? ` · ${data.band}` : ''}</p><progress value={data.coverage} max={100} aria-label={`${data.role.title} evidence coverage`} /></div>
      <p><strong>Benchmarks met</strong> {strengths.slice(0, 3).map((item) => item.topic.label).join(', ') || 'None with sufficient evidence yet.'}</p>
      <p><strong>Priority gaps</strong> {gaps.slice(0, 3).map((item) => item.topic.label).join(', ') || 'None among sufficiently assessed topics.'}</p>
      <p><strong>Unmeasured</strong> {data.role.unmeasured.join(', ')}</p>
      {suggestions[0] && <p><strong>{taskLabels[suggestions[0].kind]} · {suggestions[0].label}</strong> {suggestions[0].reason}</p>}
      <div className="intelligence-links">
        <a className="text-link" href={intelligenceHref('skill-gaps', { role: data.role.slug })}>View role evidence and recommendations</a>
        <TargetRole role={data.role} primary={primary} onUpdated={onUpdated} onSessionExpired={onSessionExpired} />
      </div>
    </article>
  )
}
