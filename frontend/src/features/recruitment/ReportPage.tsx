import { Printer } from 'lucide-react'
import { lazy, Suspense, useCallback } from 'react'
import { recruitmentApi } from '../../api/recruitment'
import type { RecruitmentReport, TopicEvidence } from '../../api/recruitment'
import { pageHref } from '../../navigation'
import { AssessmentHeading, AssessmentLoad, dateLabel, duration, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { recruitmentHistory, simulationHref, StatusLabel, useRecruitmentAction } from './shared'

const ReportChart = lazy(() => import('./ReportChart'))

export function RecruitmentReportPage({ id, onSessionExpired }: SessionAware & { id: string }) {
  const request = useCallback((signal: AbortSignal) => recruitmentApi.report(id, signal), [id])
  const load = useAssessmentLoad(request, onSessionExpired)
  return (
    <div className="recruitment-report">
      <AssessmentHeading title="Recruitment report" detail={load.data && `${load.data.template.title} · ${load.data.template.role}` || undefined}>
        <div className="question-tools report-controls">
          <a className="secondary-button" href={recruitmentHistory}>Recruitment history</a>
          {load.data && <button className="secondary-button" type="button" onClick={() => window.print()}><Printer size={16} aria-hidden="true" /> Print report</button>}
        </div>
      </AssessmentHeading>
      {load.data
        ? <ReportContent report={load.data} onSessionExpired={onSessionExpired} />
        : <AssessmentLoad {...load} label="Loading recruitment report…" />}
    </div>
  )
}

function ReportContent({ report, onSessionExpired }: SessionAware & { report: RecruitmentReport }) {
  const { summary, template, failure, interview } = report
  const { act, busy, error } = useRecruitmentAction(onSessionExpired)
  const failedRound = report.objective_rounds.find((round) => round.position === failure?.position)
  const strong = report.topics.filter((row) => row.evidence === 'strong')
  const weak = report.topics.filter((row) => row.evidence === 'revision')

  function repeat() {
    void act(async () => {
      const next = await recruitmentApi.create(template.slug, crypto.randomUUID())
      window.location.hash = simulationHref(next.id)
    })
  }

  return (
    <div className="recruitment-stack">
      <section className="panel assessment-panel recruitment-stack">
        <div className="assessment-section-header"><h2>Simulation outcome</h2><StatusLabel status={summary.status} /></div>
        <p className="simulation-note">Practice simulation. These thresholds and outcomes apply only to Skillion and carry no real hiring decision.</p>
        <dl className="result-metrics">
          <div><dt>Started</dt><dd>{dateLabel(summary.started_at)}</dd></div>
          <div><dt>Finished</dt><dd>{dateLabel(summary.finished_at)}</dd></div>
          <div><dt>Elapsed time</dt><dd>{duration(report.elapsed_seconds)}</dd></div>
          <div><dt>Objective rounds qualified</dt><dd>{summary.qualified} of 2</dd></div>
        </dl>
        <ul className="assessment-list">
          {template.rounds.map((config, index) => {
            const objective = report.objective_rounds.find((row) => row.position === index + 1)
            const reached = summary.attempted > index
            const reviewHref = simulationHref(summary.id, config.kind === 'interview' ? 'interview' : 'objective-review', index + 1)
            let result = reached ? 'Abandoned before submission' : 'Round not reached'
            if (objective) result = `${objective.assessment.result.score}% vs ${objective.cutoff}% simulated cutoff · ${objective.qualified ? 'Qualified' : 'Eliminated'}`
            if (config.kind === 'interview' && interview.submitted) {
              result = interview.reviewed
                ? (interview.answered > 0 ? 'Written practice and self-review completed' : 'Review closed with all prompts unanswered')
                : 'Writing stage submitted · self-review unfinished'
            }
            return (
              <li key={config.kind}>
                <div><strong>{config.title}</strong><p>{result}</p></div>
                {(objective || (config.kind === 'interview' && interview.submitted)) &&
                  <a className="text-link" href={reviewHref}>Review {config.kind === 'interview' ? 'interview' : 'answers'}</a>}
              </li>
            )
          })}
        </ul>
      </section>

      {failedRound && failure && (
        <section className="panel assessment-panel recruitment-stack" aria-labelledby="failure-heading">
          <h2 id="failure-heading">Elimination analysis</h2>
          <p><strong>{failedRound.title}</strong> scored {failure.score}% against a simulated cutoff of {failure.cutoff}%.
            The score was {failure.shortfall} percentage points below the cutoff.</p>
          <p className="assessment-muted">{failure.correct} correct · {failure.incorrect} incorrect · {failure.unanswered} unanswered</p>
          <p className="assessment-muted">
            Time used {duration(failure.time_seconds)} of {duration(failure.available_seconds)}.
            {failure.timed_out ? ' The round was submitted at the deadline.' : ' The round was submitted before the deadline.'}
          </p>
          <h3>Observed topic performance in the failed round</h3>
          <EvidenceList topics={failure.topics} />
          <h3>Difficulty breakdown in the failed round</h3>
          <ul className="assessment-list">
            {failure.difficulties.map((level) => (
              <li key={level.key}>
                <div><strong>{level.label}</strong><p>{level.correct} correct · {level.incorrect} incorrect · {level.unanswered} unanswered</p></div>
                <strong>{level.score}%</strong>
              </li>
            ))}
          </ul>
          <details className="round-details print-open">
            <summary>Questions to revise ({failure.revisions.length})</summary>
            <ol className="revision-list">
              {failure.revisions.map((row) => (
                <li key={row.position}><strong>Q{row.position} · {row.topic} · {row.outcome}</strong><p>{row.prompt}</p></li>
              ))}
            </ol>
          </details>
        </section>
      )}

      {report.objective_rounds.length > 0 && (
        <Suspense fallback={<p className="assessment-muted">Loading charts…</p>}><ReportChart report={report} /></Suspense>
      )}

      <section className="panel assessment-panel recruitment-stack">
        <h2>Interview practice</h2>
        <p className="assessment-muted">
          {interview.submitted
            ? `Automatically recorded coverage: ${interview.answered} of ${interview.expected} prompts answered.`
            : 'No interview responses were submitted.'}
          {interview.timed_out ? ' Submitted automatically at the deadline.' : ''}
        </p>
        {interview.self_ratings && interview.answered > 0 && (
          <p><strong>Student-reported rubric ratings</strong> · {interview.self_ratings.covered} covered · {interview.self_ratings.partial} partly covered · {interview.self_ratings.missing} missing</p>
        )}
        <p className="assessment-muted">A human reviewer is needed to evaluate the written responses. Interview ratings have no effect on objective qualification.</p>
      </section>

      <section className="panel assessment-panel recruitment-stack">
        <h2>Assessment evidence and practice priorities</h2>
        <p className="assessment-muted">Topic labels use accuracy among answered questions. At least three answers are required for a signal. Small samples can have multiple explanations.</p>
        <p><strong>Stronger topics in this simulation</strong> · {strong.map((row) => row.label).join(', ') || 'No qualifying signal'}</p>
        <p><strong>Topics flagged for revision</strong> · {weak.map((row) => row.label).join(', ') || 'No qualifying signal'}</p>
        <EvidenceList topics={report.topics} />
        {report.priority_topics.length > 0 && (
          <>
            <h3>Suggested practice</h3>
            <ul className="assessment-list">
              {report.priority_topics.map((topic) => (
                <li key={topic.key}>
                  <span>{topic.label} · {topic.incorrect} incorrect · {topic.unanswered} unanswered</span>
                  <a className="text-link" href={`${pageHref('assessments')}?topic=${encodeURIComponent(topic.key)}`}>Practise {topic.label}</a>
                </li>
              ))}
            </ul>
          </>
        )}
        <div className="question-tools report-controls">
          <a className="secondary-button" href={simulationHref(summary.id)}>Round progression</a>
          <button className="primary-button" type="button" disabled={busy} onClick={repeat}>Start another simulation</button>
        </div>
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
      </section>
    </div>
  )
}

function EvidenceList({ topics }: { topics: TopicEvidence[] }) {
  if (!topics.length) return <p className="assessment-muted">No submitted objective round evidence.</p>
  return (
    <ul className="assessment-list">
      {topics.map((topic) => (
        <li key={topic.key}>
          <div><strong>{topic.label}</strong>
            <p>{topic.correct}/{topic.total} correct · {topic.incorrect} incorrect · {topic.unanswered} unanswered</p>
          </div>
          <div className="evidence-status">
            <strong>{topic.accuracy === null ? 'No answers' : `${topic.accuracy}% accuracy`}</strong>
            <p>{topic.evidence === 'insufficient' ? 'Insufficient evidence' : topic.evidence === 'revision' ? 'Revision signal' : topic.evidence === 'strong' ? 'Strong signal' : 'Mixed evidence'}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}
