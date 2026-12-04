import { BarChart3, ClipboardCheck, Gauge, UsersRound } from 'lucide-react'
import { lazy, Suspense, useCallback, useState } from 'react'
import { MetricCard } from '../../components/ui/primitives'
import { institutional } from '../../api/institution'
import type { Cohort, Metric, Report } from '../../api/institution'
import { AssessmentHeading, AssessmentLoad, requestError, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { StudentDirectory } from './StudentDirectory'
import { Training } from './Training'

const Chart = lazy(() => import('./InstitutionChart'))
const sections = {
  overview: 'Cohort preparation', readiness: 'Readiness and evidence coverage', topics: 'Competency gaps',
  difficulty: 'Difficulty performance', recruitment: 'Objective recruitment', trends: 'Assessment trends',
}
const stateLabels = {
  empty: 'This cohort has no verified student enrollments.',
  suppressed: 'Cohort results are withheld because enrollment is below the privacy minimum.',
  unpublished: 'No cohort report has been published for this month.',
  roster_changed: 'This publication is withheld because the verified roster changed.',
  capacity: 'This cohort exceeds the supported size for a single report.',
}
type Filters = { section: string; role: string; category: string; template: string; sufficiency: string }
const label = (cohort: Cohort) => `${cohort.department} · Class of ${cohort.year}`
const number = (value: number | null) => value === null ? 'Withheld / unavailable' : value.toLocaleString('en-IN', { maximumFractionDigits: 2 })

export function FacultyWorkspace({ title, view, onSessionExpired }: SessionAware & { title: string; view: string }) {
  const load = useAssessmentLoad(institutional.cohorts, onSessionExpired)
  const [selected, setSelected] = useState('')
  const [institute, setInstitute] = useState('')
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7))
  const cohorts = load.data ?? []
  const institutions = new Map(cohorts.map((row) => [row.institution_id, row.institution]))
  const institution = institutions.has(institute) ? institute : institutions.keys().next().value
  const current = cohorts.filter((row) => row.institution_id === institution)
  const cohort = current.find((row) => row.id === selected) ?? current[0]
  return (
    <>
      <AssessmentHeading title={title} detail="Educational preparation and training for verified cohorts." />
      {!load.data ? <AssessmentLoad error={load.error} retry={load.retry} label="Loading authorized cohorts…" /> : cohort ? (
        <div className="intelligence-stack">
          <div className="panel assessment-panel intelligence-toolbar no-print" aria-label="Cohort filters">
            <label className="assessment-field">Institution<select value={institution} onChange={(event) => { setInstitute(event.currentTarget.value); setSelected('') }}>
              {[...institutions].map(([id, name]) => <option value={id} key={id}>{name}</option>)}
            </select></label>
            <label className="assessment-field">Department and graduation batch<select value={cohort.id} onChange={(event) => setSelected(event.currentTarget.value)}>
              {current.map((item) => <option value={item.id} key={item.id}>{label(item)}</option>)}
            </select></label>
            {!['students', 'training'].includes(view) && <label className="assessment-field">Reporting month (UTC)
              <input type="month" value={month} max={new Date().toISOString().slice(0, 7)} onChange={(event) => { if (event.currentTarget.value) setMonth(event.currentTarget.value) }} />
            </label>}
          </div>
          <div key={`${cohort.id}-${view}-${month}`}>
            {view === 'students' ? <StudentDirectory cohort={cohort} onSessionExpired={onSessionExpired} />
              : view === 'training' ? <Training cohort={cohort} onSessionExpired={onSessionExpired} />
              : <ReportWorkspace cohort={cohort} peers={current} month={month} view={view} onSessionExpired={onSessionExpired} />}
          </div>
        </div>
      ) : <section className="panel assessment-panel"><h2>No authorized cohorts</h2><p>Ask your administrator to verify your cohort or institutional assignment.</p></section>}
    </>
  )
}

function ReportWorkspace({ cohort, peers, month, view, onSessionExpired }: SessionAware & { cohort: Cohort; peers: Cohort[]; month: string; view: string }) {
  const request = useCallback((signal: AbortSignal) => institutional.report(cohort.id, month, signal), [cohort.id, month])
  const load = useAssessmentLoad(request, onSessionExpired)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [second, setSecond] = useState('')
  const [revision, setRevision] = useState(0)
  async function publish() {
    setBusy(true); setError('')
    try {
      await institutional.publish(cohort.id, month)
      load.refresh()
      setRevision((value) => value + 1)
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }

  if (!load.data) return <AssessmentLoad error={load.error} retry={load.retry} label="Loading cohort publication…" />
  const report = load.data
  const other = peers.find((row) => row.id === second)
  const exportEnabled = view === 'reports'
  return (
    <div className="intelligence-stack">
      <section className="panel assessment-panel institution-panel staff-report-header">
        <div className="assessment-section-header"><h2>{cohort.institution} · {label(cohort)}</h2><span className="intelligence-chip">Privacy minimum {report.minimum}</span></div>
        <p className="assessment-muted">Reporting window {report.period} through {new Date(report.through).toLocaleString('en-IN', { timeZone: 'UTC' })} UTC · Algorithm {report.algorithm}</p>
        {report.state !== 'published' ? <>
          <p className="publication-state" role="status">{stateLabels[report.state]}</p>
          {report.state === 'unpublished' && month === new Date().toISOString().slice(0, 7) &&
            <><p>This publishes one fixed report for the current month. The same protected figures will appear in comparisons and CSV exports.</p>
              <button className="primary-button" type="button" disabled={busy} onClick={() => void publish()}>{busy ? 'Publishing…' : 'Publish cohort report'}</button></>}
          {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        </> : <ReportContent report={report} view={view} exportEnabled={exportEnabled} />}
        {exportEnabled && report.state !== 'published' && <a className="secondary-button no-print" href={institutional.exportUrl(report.cohort_id, { period: report.period })}>Export availability CSV</a>}
      </section>
      {(view === 'cohorts' || view === 'overview') && <InstitutionOverview key={revision} institution={cohort.institution_id} month={month} onSessionExpired={onSessionExpired} />}
      {(view === 'cohorts' || view === 'overview') && <section className="panel assessment-panel institution-panel">
        <h2>Compare authorized cohorts</h2>
        <p className="assessment-muted">Each department-and-batch cell keeps its own denominator. Comparisons use a matching reporting cut.</p>
        <label className="assessment-field no-print">Comparison cohort
          <select value={second} onChange={(event) => setSecond(event.currentTarget.value)}>
            <option value="">Choose another cohort</option>{peers.filter((item) => item.id !== cohort.id).map((item) => <option key={item.id} value={item.id}>{label(item)}</option>)}
          </select>
        </label>
        {other && <Comparison key={other.id} cohort={other} report={report} month={month} onSessionExpired={onSessionExpired} />}
      </section>}
    </div>
  )
}

function InstitutionOverview({ institution, month, onSessionExpired }: SessionAware & { institution: string; month: string }) {
  const request = useCallback((signal: AbortSignal) => institutional.overview(institution, month, signal), [institution, month])
  const load = useAssessmentLoad(request, onSessionExpired)
  const names = ['Verified enrollment', 'Assessment participation', 'Recruitment participation', 'Readiness available', 'Verified learning activity']
  if (!load.data) return <AssessmentLoad error={load.error} retry={load.retry} label="Loading institutional overview…" />
  return <section className="panel assessment-panel institution-panel">
    <h2>Institutional cohort overview</h2>
    <p className="assessment-muted">Authorized department and batch cells. Each published value uses its own sample and reporting cut.</p>
    <div className="intelligence-table-scroll" tabIndex={0} role="region" aria-label="Institutional cohort overview">
      <table className="intelligence-table">
        <thead><tr><th scope="col">Department and batch</th><th scope="col">Publication</th>{names.map((name) => <th scope="col" key={name}>{name}</th>)}</tr></thead>
        <tbody>{load.data.cohorts.map((item) => <tr key={item.id}>
          <th scope="row">{label(item)}</th><td>{item.through ? `${item.through.slice(0, 16).replace('T', ' ')} UTC` : stateLabels[item.state as Exclude<Report['state'], 'published'>]}</td>
          {names.map((name) => {
            const metric = item.metrics[name]
            return <td key={name}>{metric?.value != null ? `${number(metric.value)}${metric.unit === 'percent' ? '%' : ''}${metric.denominator != null ? ` (n=${metric.denominator})` : ''}` : '—'}</td>
          })}
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}

function Comparison({ cohort, report, month, onSessionExpired }: SessionAware & { cohort: Cohort; report: Report; month: string }) {
  const request = useCallback((signal: AbortSignal) => institutional.report(cohort.id, month, signal), [cohort.id, month])
  const load = useAssessmentLoad(request, onSessionExpired)
  if (!load.data) return <AssessmentLoad error={load.error} retry={load.retry} />
  const other = load.data
  if (other.state !== 'published' || report.state !== 'published') return <p>Comparable published evidence is unavailable for these cohorts.</p>
  if (other.through !== report.through) return <p>The publications use different reporting cuts. Open each cohort to inspect its own period.</p>
  const participating = other.rows.filter((row) => row.section === 'overview')
  return <MetricTable rows={report.rows.filter((row) => row.section === 'overview').flatMap((row) => {
    const peer = participating.find((item) => item.metric === row.metric)
    return peer ? [{...row, group: 'Selected cohort'}, {...peer, group: label(cohort)}] : [{...row, group: 'Selected cohort'}]
  })} />
}

function ReportContent({ report, view, exportEnabled }: { report: Report; view: string; exportEnabled: boolean }) {
  const [filters, setFilters] = useState<Filters>({ section: view === 'cohorts' ? 'overview' : view === 'reports' ? '' : view, role: '', category: '', template: '', sufficiency: '' })
  const data = report.rows.filter((row) => Object.entries(filters).every(([key, value]) => !value || row[key as keyof Filters] === value))
  const visuals = data.filter((row) => row.value !== null && row.unit === 'percent').slice(0, 10)
  const priorities = report.priorities.filter((row) => (!filters.role || row.role === filters.role) && (!filters.category || row.category === filters.category))
  function pick(filter: keyof Filters, value: string) { setFilters((old) => ({ ...old, [filter]: value })) }
  return <>
    {view === 'overview' && <section className="metric-grid staff-metric-grid" aria-label="Cohort summary">
      {([{ name: 'Verified enrollment', icon: UsersRound, tone: '' },
        { name: 'Assessment participation', icon: ClipboardCheck, tone: 'blue' },
        { name: 'Readiness available', icon: Gauge, tone: 'green' },
      ]).map(({ name, icon, tone }) => {
        const metric = report.rows.find((row) => row.section === 'overview' && row.metric === name && row.group === 'Cohort')
        return <MetricCard key={name} label={name} icon={icon} tone={tone}
          value={metric?.value == null ? null : `${number(metric.value)}${metric.unit === 'percent' ? '%' : ''}`}
          note={metric?.denominator != null ? `Published sample n = ${metric.denominator}` : metric?.value == null ? 'Withheld or unavailable' : 'Verified cohort members'} />
      })}
    </section>}
    <div className="intelligence-toolbar no-print report-filters">
      <label className="assessment-field">Report section<select value={filters.section} onChange={(event) => pick('section', event.currentTarget.value)}>
        <option value="">All published measures</option>{Object.entries(sections).map(([key, name]) => <option value={key} key={key}>{name}</option>)}
      </select></label>
      {([['role', 'Career role'], ['category', 'Assessment category'], ['template', 'Recruitment template'], ['sufficiency', 'Evidence sufficiency']] as const).map(([key, label]) => {
        const options = [...new Set(report.rows.flatMap((row) => row[key] ? [row[key]] : []))]
        return <label className="assessment-field" key={key}>{label}<select value={filters[key]} onChange={(event) => pick(key, event.currentTarget.value)}>
          <option value="">All published</option>{options.map((value) => <option value={value} key={value}>{value}</option>)}
        </select></label>
      })}
    </div>
    {visuals.length > 0 && <Suspense fallback={<p role="status">Loading chart…</p>}><Chart rows={visuals} /></Suspense>}
    {data.length ? <MetricTable rows={data} /> : <p className="publication-state"><BarChart3 size={17} aria-hidden="true" /> No published measures match these filters. Small groups and missing evidence can limit reporting.</p>}
    {(view === 'overview' || view === 'topics' || view === 'reports') && !filters.template && !filters.sufficiency &&
      <section aria-label="Suggested cohort training">
        <h3>Recommended training priorities</h3>
        {priorities.length ? <ol className="intelligence-recommendations">{priorities.map((row, index) => <li key={index}>
          <strong>{row.topic} · {row.format}</strong>
          {row.role && <p>{row.role} · role v{row.version}</p>}
          <p>{row.evidence} {row.difficulty} difficulty. {row.objective}</p><p className="assessment-muted">{row.limitation}</p>
        </li>)}</ol> : <p>There is not enough publishable evidence to recommend cohort training in this view.</p>}
      </section>}
    {exportEnabled && <div className="intelligence-toolbar no-print">
      <a className="secondary-button" href={institutional.exportUrl(report.cohort_id, { ...filters, period: report.period })}>Download CSV</a>
      <button type="button" className="secondary-button" onClick={() => window.print()}>Print report</button>
    </div>}
  </>
}

function MetricTable({ rows }: { rows: Metric[] }) {
  return <div className="intelligence-table-scroll" tabIndex={0} role="region" aria-label="Published metric data">
    <table className="intelligence-table">
      <thead><tr><th scope="col">Metric</th><th scope="col">Group</th><th scope="col">Value</th><th scope="col">Sample</th><th scope="col">Definition</th></tr></thead>
      <tbody>{rows.map((row, index) => <tr key={index}><th scope="row">{row.metric}</th>
        <td>{row.group}{row.role && <small className="institution-version">{row.role} · v{row.version}</small>}</td>
        <td>{number(row.value)}{row.value !== null && row.unit === 'percent' ? '%' : ''}</td><td>{row.denominator ?? '—'}</td><td>{row.definition}</td></tr>)}</tbody>
    </table>
  </div>
}
