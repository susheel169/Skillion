import { ArrowRight, Check, CircleMinus, RotateCcw, X } from 'lucide-react'
import { lazy, Suspense, useCallback, useState } from 'react'
import { assessmentApi } from '../../api/assessments'
import type { Result } from '../../api/assessments'
import { ScoreRing } from '../../components/ui/primitives'
import { pageHref } from '../../navigation'
import {
  AssessmentHeading, AssessmentLoad, attemptHref, dateLabel, duration, requestError, titleCase, useAssessmentLoad,
} from './shared'
import type { SessionAware } from './shared'

const TopicChart = lazy(() => import('./TopicChart'))

export function ResultsPage({ id, onSessionExpired }: SessionAware & { id: string }) {
  const request = useCallback((signal: AbortSignal) => assessmentApi.result(id, signal), [id])
  const { data, error, retry } = useAssessmentLoad(request, onSessionExpired)
  if (data) return <ResultsContent item={data} onSessionExpired={onSessionExpired} />

  return (
    <>
      <AssessmentHeading title="Assessment results">
        <a className="secondary-button" href={attemptHref(id)}>Return to attempt</a>
      </AssessmentHeading>
      <AssessmentLoad error={error} retry={retry} label="Loading your results…" />
    </>
  )
}

export function ResultsContent({
  item, onSessionExpired, recruitmentHref,
}: SessionAware & { item: Result; recruitmentHref?: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { result } = item

  async function retake() {
    setBusy(true)
    setError('')
    try {
      const attempt = await assessmentApi.retake(item.id)
      window.location.hash = attemptHref(attempt.id)
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AssessmentHeading title="Assessment results" detail={`${item.title} · ${titleCase(item.mode)} · ${dateLabel(item.completed_at)}`}>
        <a href={recruitmentHref ?? pageHref('assessment-history')} className="secondary-button">{recruitmentHref ? 'Return to simulation' : 'Assessment history'} <ArrowRight size={16} aria-hidden="true" /></a>
      </AssessmentHeading>

      <section className="panel assessment-panel result-overview" aria-label="Assessment overview">
        <div className="result-score">
          <ScoreRing value={result.score} valueLabel={String(result.score)} label="Assessment score" />
          <p>Assessment score</p>
        </div>
        <div>
          <dl className="result-metrics">
            <div><dt>Correct</dt><dd>{result.correct}</dd></div>
            <div><dt>Incorrect</dt><dd>{result.incorrect}</dd></div>
            <div><dt>Unanswered</dt><dd>{result.unanswered}</dd></div>
            <div><dt>Accuracy</dt><dd>{result.accuracy}%</dd></div>
            <div><dt>Time taken</dt><dd>{duration(result.duration_seconds)}</dd></div>
          </dl>
          <p className="assessment-muted section-note">
            {result.timed_out ? 'Automatically submitted at the time limit. ' : ''}
            This score describes this assessment. Placement readiness requires a separate evaluation.
          </p>
        </div>
      </section>

      <div className="assessment-report-grid">
        <section className="panel assessment-panel" aria-labelledby="topic-performance-heading">
          <h2 id="topic-performance-heading">Topic performance</h2>
          <Suspense fallback={<p className="assessment-muted section-note">Loading topic chart…</p>}>
            <TopicChart topics={result.topics} />
          </Suspense>
          <ul className="assessment-list topic-breakdown">
            {result.topics.map((topic) => (
              <li key={topic.key}><span>{topic.label}</span><strong>{topic.correct}/{topic.total} correct</strong></li>
            ))}
          </ul>
        </section>
        <section className="panel assessment-panel" aria-labelledby="difficulty-breakdown-heading">
          <h2 id="difficulty-breakdown-heading">Difficulty breakdown</h2>
          <ul className="assessment-list">
            {result.difficulties.map((level) => (
              <li key={level.key}>
                <div><strong>{level.label}</strong><p>{level.correct} correct · {level.incorrect} incorrect · {level.unanswered} unanswered</p></div>
                <strong>{level.score}%</strong>
              </li>
            ))}
          </ul>
          <dl className="practice-insights">
            <div><dt>Strong topics</dt><dd>{result.strengths.join(', ') || 'No strong topic signal in this attempt.'}</dd></div>
            <div><dt>Weak topics</dt><dd>{result.weaknesses.join(', ') || 'No weak topic signal in this attempt.'}</dd></div>
            <div><dt>Suggested practice topics</dt><dd>{result.practice_topics.join(', ') || 'You scored full marks on the topics in this attempt.'}</dd></div>
          </dl>
          <p className="assessment-muted section-note">Strength and weakness labels need at least three answered questions in a topic.</p>
        </section>
      </div>

      <section className="panel assessment-panel" aria-labelledby="answer-review-heading">
        <div className="assessment-section-header">
          <div>
            <h2 id="answer-review-heading">Answer review</h2>
            <p className="assessment-muted section-note">Open a question to see the correct answer and explanation.</p>
          </div>
          {!recruitmentHref && <button className="primary-button" type="button" disabled={busy} onClick={() => void retake()}>
            <RotateCcw size={16} aria-hidden="true" /> {busy ? 'Starting…' : 'Retake assessment'}
          </button>}
        </div>
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}
        <div className="review-list">
          {item.review.map((question) => {
            const correct = question.selected_index === question.correct_index
            const skipped = question.selected_index === null
            const Status = correct ? Check : skipped ? CircleMinus : X
            return (
              <details className="review-item" key={question.position}>
                <summary><span className="question-prompt">{question.position}. {question.prompt}</span>
                  <span className={`review-status${correct ? ' review-correct' : skipped ? '' : ' review-incorrect'}`}>
                    <Status size={15} aria-hidden="true" /> {correct ? 'Correct' : skipped ? 'Unanswered' : 'Incorrect'}
                  </span>
                </summary>
                <div className="review-content">
                  <p><strong>Your answer</strong> {question.selected_index === null ? 'Unanswered' : question.options[question.selected_index]}</p>
                  <p><strong>Correct answer</strong> {question.options[question.correct_index]}</p>
                  <p><strong>Explanation</strong> {question.explanation}</p>
                </div>
              </details>
            )
          })}
        </div>
      </section>
    </>
  )
}
