import { useCallback, useState } from 'react'
import { institutional } from '../../api/institution'
import type { Cohort } from '../../api/institution'
import { AssessmentLoad, dateLabel, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { Methodology, ReadinessAtGlance } from '../intelligence/shared'

export function StudentDirectory({ cohort, onSessionExpired }: SessionAware & { cohort: Cohort }) {
  const [draft, setDraft] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [sort, setSort] = useState('name')
  const [selected, setSelected] = useState('')
  const request = useCallback((signal: AbortSignal) => institutional.students(cohort.id, page, search, sort, signal), [cohort.id, page, search, sort])
  const load = useAssessmentLoad(request, onSessionExpired, cohort.individual)
  if (!cohort.individual) return <p className="panel assessment-panel">Individual support access requires a separate staff permission for this cohort.</p>
  if (selected) return <StudentSummary id={cohort.id} student={selected} back={() => setSelected('')} onSessionExpired={onSessionExpired} />
  return (
    <section className="panel assessment-panel institution-panel">
      <h2>Student preparation directory</h2>
      <p className="assessment-muted">Active verified members · Scored evidence from the last 90 days · Neutral sorting</p>
      <form className="intelligence-toolbar" onSubmit={(event) => { event.preventDefault(); setPage(1); setSearch(draft) }}>
        <label className="assessment-field">Name or roll number<input value={draft} maxLength={100} onChange={(event) => setDraft(event.currentTarget.value)} /></label>
        <label className="assessment-field">Sort by<select value={sort} onChange={(event) => {setPage(1); setSort(event.currentTarget.value)}}>
          <option value="name">Name</option><option value="roll">Roll number</option>
        </select></label>
        <button className="secondary-button" type="submit">Search students</button>
      </form>
      {load.data ? (
        <>
          <p>{load.data.total} matching students</p>
          <div className="intelligence-table-scroll" tabIndex={0} role="region" aria-label="Preparation directory table">
            <table className="intelligence-table">
              <thead><tr>{['Student', 'Roll', 'Target role', 'Weighted coverage', 'Preparation band', 'Assessments', 'Qualified rounds', 'Learning verified / manual', 'Last scored activity', 'Summary'].map((value) => <th scope="col" key={value}>{value}</th>)}</tr></thead>
              <tbody>{load.data.students.map((row) => <tr key={row.id}>
                <th scope="row">{row.name}</th><td>{row.roll}</td><td>{row.role}</td><td>{row.coverage}%</td><td>{row.band ?? 'Insufficient evidence'}</td>
                <td>{row.assessed}</td><td>{row.qualified}/{row.rounds}</td><td>{row.verified}/{row.manual}</td><td>{row.last ? dateLabel(row.last) : 'None'}</td>
                <td><button className="text-link" type="button" aria-label={`Open summary for ${row.name}`} onClick={() => setSelected(row.id)}>Open</button></td>
              </tr>)}</tbody>
            </table>
          </div>
          <div className="intelligence-toolbar">
            <button type="button" className="secondary-button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page}</span>
            <button type="button" className="secondary-button" disabled={page * 20 >= load.data.total} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </>
      ) : <AssessmentLoad error={load.error} retry={load.retry} label="Loading the student directory…" />}
    </section>
  )
}

function StudentSummary({ id, student, back, onSessionExpired }: SessionAware & { id: string; student: string; back: () => void }) {
  const request = useCallback((signal: AbortSignal) => institutional.individual(id, student, signal), [id, student])
  const load = useAssessmentLoad(request, onSessionExpired)
  return (
    <section className="panel assessment-panel institution-panel">
      <button className="text-link no-print" type="button" onClick={back}>Back to directory</button>
      {load.data ? <>
        <h2>{load.data.name} · Preparation summary</h2>
        <p>{load.data.roll} · {load.data.role}</p>
        <ReadinessAtGlance data={load.data.preparation} />
        <Methodology data={load.data.preparation} />
        <h3>Recent assessments</h3>
        <ul className="intelligence-evidence-list">{load.data.recent.map((a, index) => <li key={index}>{dateLabel(a.completed_at)} · {a.score}%</li>)}</ul>
        <h3>Objective recruitment practice</h3>
        <ul className="intelligence-evidence-list">{load.data.objective.map((a, index) => <li key={index}>{dateLabel(a.completed_at)} · {a.stage} · {a.score}% against {a.cutoff}% · {a.qualified ? 'Qualified' : 'Below simulated cutoff'}</li>)}</ul>
        <h3>Preparation priorities</h3>
        <ul className="intelligence-evidence-list">{load.data.preparation.competencies.filter((row) => row.remaining || row.gap).sort((a, b) => b.weight - a.weight).slice(0, 4).map((row) => <li key={row.topic.topic}>{row.topic.label} · {row.remaining ? `Collect ${row.remaining} more distinct questions` : `Close the ${row.gap?.toFixed(1)}-point benchmark gap`}</li>)}</ul>
        <p>{load.data.verified} assessment-verified tasks · {load.data.manual} self-reported tasks</p>
        <button className="secondary-button no-print" type="button" onClick={() => window.print()}>Print student summary</button>
      </> : <AssessmentLoad error={load.error} retry={load.retry} />}
    </section>
  )
}
