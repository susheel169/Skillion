import { ArrowRight, ArrowUpRight, BookOpen, ClipboardCheck, Compass, Gauge, Info, Layers3, ListChecks, MessagesSquare, ScanLine, Target } from 'lucide-react'
import { lazy, Suspense, useRef } from 'react'
import { intelligenceApi } from '../../api/intelligence'
import type { Overview } from '../../api/intelligence'
import { insufficient, intelligenceHref, Methodology, pct, quantity, taskLabels } from '../intelligence/shared'
import { institutional } from '../../api/institution'
import { assessmentApi } from '../../api/assessments'
import { recruitmentApi, statusLabel } from '../../api/recruitment'
import { recruitmentHistory, SimulationList } from '../recruitment/shared'
import { ErrorNotice, LoadingCard, MetricCard, ScoreRing } from '../../components/ui/primitives'
import { pageHref } from '../../navigation'
import { dateLabel, resultHref, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'

const AssessmentTrend = lazy(() => import('./ReadinessTrend'))
const HistoryChart = lazy(() => import('../intelligence/HistoryChart'))

export function Dashboard({ userName, onSessionExpired }: SessionAware & { userName: string }) {
  const evidenceDialog = useRef<HTMLDialogElement>(null)
  const assessment = useAssessmentLoad(assessmentApi.dashboard, onSessionExpired)
  const recruitment = useAssessmentLoad(recruitmentApi.dashboard, onSessionExpired)
  const intelligence = useAssessmentLoad(intelligenceApi.dashboard, onSessionExpired)
  const assigned = useAssessmentLoad(institutional.assigned, onSessionExpired)
  const readiness = intelligence.data?.readiness
  const next = intelligence.data?.suggestions[0]
  const data = assessment.data
  const nextHref = next && readiness
    ? intelligenceHref('skill-gaps', { role: readiness.role.slug, topic: next.topic })
    : pageHref('assessments')
  const active = assigned.data?.filter((item) => item.status === 'published' && !['verified', 'self_reported'].includes(item.participation)) ?? []

  return <>
    <div className="page-heading home-heading">
      <div><span className="eyebrow">Preparation overview</span><h1 id="page-heading" tabIndex={-1}>Placement Readiness</h1><p>Welcome, {userName}. Pick up your preparation from here.</p></div>
      <a className="secondary-button" href={pageHref('career-alignment')}><Compass size={17} aria-hidden="true" /> Explore career roles</a>
    </div>

    <div className="dashboard-bento">
      <div className="bento-hero">
        {intelligence.data ? <ReadinessHero overview={intelligence.data} explain={() => evidenceDialog.current?.showModal()} />
          : intelligence.error ? <div className="panel assessment-panel"><ErrorNotice message={intelligence.error} onRetry={intelligence.retry} /></div>
            : <LoadingCard label="Loading readiness evidence…" />}
      </div>
      <section className="panel bento-next" aria-labelledby="next-step">
        <div className="panel-header"><span className="metric-icon"><Target size={19} aria-hidden="true" /></span><a className="icon-button" href={nextHref} aria-label="Open recommended next step"><ArrowUpRight size={16} aria-hidden="true" /></a></div>
        <p className="eyebrow">Recommended next action</p>
        <h2 id="next-step">{next?.label ?? 'Start with practice'}</h2>
        <p>{next?.reason ?? 'Choose an aptitude or technical assessment to build your preparation record.'}</p>
        <a className="primary-button" href={nextHref}>{next ? 'View recommended practice' : 'Explore assessments'} <ArrowRight size={16} aria-hidden="true" /></a>
      </section>
      <section className="metric-grid bento-metrics" aria-label="Preparation activity">
        <MetricCard label="Assessments completed" value={data?.completed ?? null} note={data ? `${data.categories.aptitude} aptitude · ${data.categories.technical} technical` : 'Standalone aptitude and technical'} icon={ClipboardCheck} tone="blue" />
        <MetricCard label="Simulations completed" value={recruitment.data?.completed ?? null} note="Finished with interview self-review" icon={MessagesSquare} tone="green" />
        <MetricCard label="Skills evaluated" value={data?.evaluated_topics ?? null} note="Topics with answered questions" icon={Layers3} tone="amber" />
      </section>

      <div className="bento-history">
        {readiness ? <Suspense fallback={<LoadingCard label="Loading readiness history…" />}>
          <HistoryChart role={readiness.role.slug} onSessionExpired={onSessionExpired} />
        </Suspense> : <section className="panel assessment-panel"><h2>Readiness history</h2><p className="assessment-muted section-note">Recorded snapshots appear when your readiness data is available.</p></section>}
      </div>
      <div className="bento-plans">
        <section className="panel dashboard-compact" aria-labelledby="plan-title">
          <div className="panel-header"><span className="metric-icon blue"><BookOpen size={18} aria-hidden="true" /></span><h2 id="plan-title">Learning plan</h2></div>
          {intelligence.data?.progress.total ? <div className="dashboard-progress">
            <progress value={intelligence.data.progress.verified + intelligence.data.progress.manual} max={intelligence.data.progress.total} aria-label="Learning plan tasks completed" />
            <p>{intelligence.data.progress.verified} assessment-verified · {intelligence.data.progress.manual} self-reported · {intelligence.data.progress.pending} pending</p>
          </div> : <p>Set aside study time for the topics your target role needs.</p>}
          <a className="text-link" href={pageHref('learning-plan')}>Open learning plan <ArrowUpRight size={15} aria-hidden="true" /></a>
        </section>
        <section className="panel dashboard-compact" aria-labelledby="training-title">
          <div className="panel-header"><span className="metric-icon green"><ListChecks size={18} aria-hidden="true" /></span><h2 id="training-title">Assigned training</h2></div>
          {assigned.error ? <ErrorNotice message={assigned.error} onRetry={assigned.retry} />
            : active.length ? <ul className="dashboard-training-list">{active.slice(0, 2).map((item) => <li key={item.id}><strong>{item.title}</strong><span>Due {dateLabel(item.due)} UTC</span></li>)}</ul>
              : <p>{assigned.data?.length ? 'Your training history is available.' : assigned.data ? 'No pending institutional training.' : 'Checking your assignments…'}</p>}
          <a className="text-link" href={pageHref('assigned-training')}>View training <ArrowUpRight size={15} aria-hidden="true" /></a>
        </section>
      </div>

      <div className="bento-performance"><Suspense fallback={<LoadingCard label="Loading assessment performance…" />}>
        <AssessmentTrend history={data?.daily_scores ?? null} />
      </Suspense></div>
      <section className="panel dashboard-compact bento-priorities" aria-labelledby="priority-heading">
        <div className="panel-header"><span className="metric-icon amber"><Layers3 size={18} aria-hidden="true" /></span><h2 id="priority-heading">Improvement priorities</h2></div>
        {intelligence.data?.suggestions.length ? <ol className="dashboard-priority-list">{intelligence.data.suggestions.slice(0, 3).map((row) => <li key={row.topic}><strong>{row.label}</strong><span>{taskLabels[row.kind]}</span></li>)}</ol>
          : <p>Your assessment evidence will guide these priorities.</p>}
        <a className="text-link" href={pageHref('skill-gaps')}>See competency gaps <ArrowUpRight size={15} aria-hidden="true" /></a>
      </section>

      <section className="panel dashboard-compact bento-assessment-activity" aria-labelledby="recent-activity-heading">
        <div className="panel-header"><div><h2 id="recent-activity-heading">Recent assessment activity</h2>
          {data?.average_score != null && <p>Average score {data.average_score}% · Average accuracy {data.average_accuracy}%</p>}</div>
          <a className="text-link" href={pageHref('assessment-history')}>Assessment history <ArrowUpRight size={15} aria-hidden="true" /></a>
        </div>
        {assessment.error ? <ErrorNotice message={assessment.error} onRetry={assessment.retry} /> : data?.recent.length
          ? <ul className="assessment-list">{data.recent.map((item) => <li key={item.id}><div><strong>{item.title}</strong><p>{dateLabel(item.completed_at)} · {item.result.score}% score</p></div>
            <a className="text-link" href={resultHref(item.id)}>View results</a></li>)}</ul>
          : <p>{data ? 'Completed assessments will appear here.' : 'Loading your activity…'}</p>}
      </section>

      <section className="panel dashboard-compact bento-recruitment" aria-labelledby="recruitment-activity-heading">
        <div className="panel-header"><div><h2 id="recruitment-activity-heading">Recent recruitment activity</h2><p>Objective evidence and written practice</p></div>
          <a className="text-link" href={recruitmentHistory}>Recruitment history <ArrowUpRight size={15} aria-hidden="true" /></a>
        </div>
        {recruitment.error ? <ErrorNotice message={recruitment.error} onRetry={recruitment.retry} /> : recruitment.data ? <>
          <dl className="result-metrics recruitment-dashboard-metrics">
            <div><dt>Simulations attempted</dt><dd>{recruitment.data.attempted}</dd></div>
            <div><dt>Objective rounds qualified</dt><dd>{recruitment.data.objective_qualified}</dd></div>
            <div><dt>Latest simulation outcome</dt><dd>{recruitment.data.recent[0] ? statusLabel[recruitment.data.recent[0].status] : 'No attempts yet'}</dd></div>
          </dl>
          <SimulationList entries={recruitment.data.recent} />
        </> : <p>Loading your recruitment activity…</p>}
        {intelligence.data && <details className="intelligence-details objective-details">
          <summary>Objective signals and interview practice</summary>
          <p>{intelligence.data.objective.rounds > 0
            ? `${intelligence.data.objective.qualified} of ${intelligence.data.objective.rounds} scored rounds qualified (${pct(intelligence.data.objective.rate)}). Latest round ${pct(intelligence.data.objective.latest_score)} against a ${pct(intelligence.data.objective.latest_cutoff)} simulated cutoff.`
            : 'No scored objective rounds in the evidence window.'}</p>
          {intelligence.data.objective.timed_score !== null && <p>{pct(intelligence.data.objective.timed_score)} correct on {intelligence.data.objective.timed_distinct} latest distinct timed questions.</p>}
          <p>Written interview practice: {intelligence.data.objective.interview_submitted} submitted · {intelligence.data.objective.interview_self_reviewed} self-reviewed.</p>
        </details>}
      </section>
    </div>
    <dialog className="readiness-dialog" aria-labelledby="evidence-heading" ref={evidenceDialog}>
      <span className="metric-icon"><Gauge size={19} aria-hidden="true" /></span>
      <h2 id="evidence-heading">How readiness works</h2>
      {readiness ? <Methodology data={readiness} /> : <p>The student index uses scored questions from finalized assessments and objective recruitment rounds.</p>}
      <form method="dialog"><button className="dialog-close" type="submit">Close</button></form>
    </dialog>
  </>
}

function ReadinessHero({ overview, explain }: { overview: Overview; explain: () => void }) {
  const { readiness } = overview
  const demonstrated = readiness.competencies.filter((row) => row.eligible).length
  const gap = Math.max(0, readiness.minimum_role_questions - readiness.eligible_questions)
  const critical = readiness.competencies.filter((row) => readiness.missing_critical.includes(row.topic.topic)).map((row) => row.topic.label)
  return <section className="panel readiness-hero" aria-labelledby="baseline-heading">
    <div className="readiness-hero-copy">
      <span className="eyebrow">Target career role</span>
      <a className="readiness-role" href={intelligenceHref('skill-gaps', { role: readiness.role.slug })}><Compass size={16} aria-hidden="true" /> {readiness.role.title} <ArrowUpRight size={14} aria-hidden="true" /></a>
      <h2 id="baseline-heading">{readiness.index === null ? insufficient : readiness.band}</h2>
      {readiness.index === null
        ? <p>{gap > 0 ? `Collect at least ${gap} more distinct scored questions in eligible topics. ` : ''}{critical.length > 0 ? `Critical topics still need evidence in ${critical.join(', ')}.` : 'Expand evidence coverage with a targeted assessment.'}</p>
        : <p>Your preparation index compares scored evidence with the benchmarks for this role.</p>}
      <dl className="evidence-mini">
        <div><dt>Competencies with evidence</dt><dd>{overview.assessed_topics}<span>/{readiness.competencies.length}</span></dd></div>
        <div><dt>With sufficient evidence</dt><dd>{demonstrated}<span>/{readiness.competencies.length}</span></dd></div>
      </dl>
      <button className="text-link evidence-button" onClick={explain} type="button"><Info size={16} aria-hidden="true" /> How readiness works <ArrowRight size={15} aria-hidden="true" /></button>
    </div>
    <div className="readiness-instrument metric-card">
      <span className="instrument-label"><Gauge size={15} aria-hidden="true" /> Readiness index</span>
      {readiness.index === null
        ? <div className="readiness-pending"><ScanLine size={34} aria-hidden="true" strokeWidth={1.25} /><span className="metric-value"><span className="visually-hidden">Unavailable</span></span><strong>Evidence needed</strong></div>
        : <>
          <ScoreRing value={readiness.index} valueLabel={quantity(readiness.index)} label="Role readiness index" />
          <span className="metric-value visually-hidden">{quantity(readiness.index)}</span>
        </>}
      <div className="instrument-coverage">
        <p>{pct(readiness.coverage)} evidence coverage</p>
        <progress max={100} value={readiness.coverage} aria-label="Weighted evidence coverage" />
        <span>Minimum {pct(readiness.minimum_coverage)}</span>
      </div>
    </div>
  </section>
}
