import { ArrowLeft, ArrowRight, Check, Flag, Timer } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { assessmentApi } from '../../api/assessments'
import type { Attempt, SavedAnswer } from '../../api/assessments'
import { ApiError } from '../../api/client'
import { pageHref, replaceHash } from '../../navigation'
import {
  AssessmentHeading, AssessmentLoad, duration, requestError, resultHref, titleCase, useAssessmentLoad,
} from './shared'
import type { SessionAware } from './shared'

interface Props extends SessionAware {
  id: string
}

export function AttemptPage({ id, onSessionExpired }: Props) {
  const request = useCallback((signal: AbortSignal) => assessmentApi.load(id, signal), [id])
  const { data, error, retry } = useAssessmentLoad(request, onSessionExpired)

  useEffect(() => {
    if (data?.completed_at) replaceHash(resultHref(data.id))
  }, [data])

  if (data && !data.completed_at) return <AttemptForm initial={data} onSessionExpired={onSessionExpired} />
  return (
    <>
      <AssessmentHeading title="Assessment attempt" />
      <AssessmentLoad error={error} retry={retry} label="Opening your saved assessment…" />
    </>
  )
}

interface RunnerActions {
  save: (id: string, position: number, update: SavedAnswer) => Promise<void>
  submit: (id: string) => Promise<unknown>
  closedHref: (id: string) => string
  backHref: string
  backLabel: string
}

const ordinaryActions: RunnerActions = {
  save: assessmentApi.save, submit: assessmentApi.submit, closedHref: resultHref,
  backHref: pageHref('assessments'), backLabel: 'Assessments',
}

export function AttemptForm({
  initial, onSessionExpired, actions = ordinaryActions,
}: SessionAware & { initial: Attempt; actions?: RunnerActions }) {
  const [questions, setQuestions] = useState(initial.questions)
  const [index, setIndex] = useState(() => Math.max(0, initial.questions.findIndex((item) => item.selected_index === null)))
  const [saving, setSaving] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const action = useRef(false)
  const automaticRequest = useRef(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const questionHeading = useRef<HTMLHeadingElement>(null)
  const [clock] = useState(() => ({
    start: performance.now(),
    available: initial.deadline ? Date.parse(initial.deadline) - Date.parse(initial.server_now) : null,
  }))
  const [secondsLeft, setSecondsLeft] = useState(
    () => clock.available === null ? null : Math.max(0, Math.ceil(clock.available / 1000)),
  )
  const question = questions[index]
  const answered = questions.filter((item) => item.selected_index !== null).length
  const unanswered = questions.length - answered
  const expired = secondsLeft === 0
  const locked = saving || submitting || expired
  const id = initial.id

  useEffect(() => {
    if (clock.available === null) return
    const milliseconds = clock.available
    const tick = () => setSecondsLeft(Math.max(0, Math.ceil((milliseconds - (performance.now() - clock.start)) / 1000)))
    const timer = window.setInterval(tick, 250)
    return () => window.clearInterval(timer)
  }, [clock])

  const submit = useCallback(async () => {
    if (action.current) return
    action.current = true
    setSubmitting(true)
    setError('')
    dialog.current?.close()
    try {
      await actions.submit(id)
      replaceHash(actions.closedHref(id))
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      action.current = false
      setSubmitting(false)
    }
  }, [id, onSessionExpired, actions])

  useEffect(() => {
    if (expired && !saving && !submitting && !automaticRequest.current) {
      automaticRequest.current = true
      void submit()
    }
  }, [expired, saving, submitting, submit])

  function visit(next: number) {
    setIndex(next)
    requestAnimationFrame(() => questionHeading.current?.focus())
  }

  async function save(update: SavedAnswer) {
    if (action.current || expired) return
    action.current = true
    setSaving(true)
    setSaved(false)
    setError('')
    const position = question.position
    try {
      await actions.save(id, position, update)
      setQuestions((previous) => previous.map((item) => item.position === position ? { ...item, ...update } : item))
      setSaved(true)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 409) replaceHash(actions.closedHref(id))
      else setError(requestError(failure, onSessionExpired))
    } finally {
      action.current = false
      setSaving(false)
    }
  }

  return (
    <>
      <AssessmentHeading title={initial.title} detail={`${titleCase(initial.mode)} assessment · ${questions.length} questions`}>
        <a href={actions.backHref} className="secondary-button"><ArrowLeft size={16} aria-hidden="true" /> {actions.backLabel}</a>
      </AssessmentHeading>
      <div className="assessment-run-layout">
        <section className="panel assessment-panel question-panel" aria-labelledby="question-heading">
          <div className="question-header">
            <div>
              <p className="question-context">{question.topic_name} · {titleCase(question.difficulty)}</p>
              <p className="assessment-muted">Question {index + 1} of {questions.length}</p>
            </div>
            {secondsLeft !== null && (
              <time className={`assessment-timer${secondsLeft <= 60 ? ' timer-warning' : ''}`} aria-label="Time remaining">
                <Timer size={18} aria-hidden="true" /> {duration(secondsLeft)}
              </time>
            )}
          </div>
          {question.seen_before && <p className="intelligence-chip">Repeated question · Revision practice</p>}
          <h2 id="question-heading" ref={questionHeading} tabIndex={-1} className="question-prompt"><QuestionText text={question.prompt} /></h2>
          <fieldset className="form-fields question-options" disabled={locked}>
            <legend className="visually-hidden">Choose an answer</legend>
            {question.options.map((option, position) => (
              <label className="question-option" key={position}>
                <input
                  type="radio" name="answer" checked={question.selected_index === position}
                  onChange={() => void save({ selected_index: position, marked_for_review: question.marked_for_review })}
                />
                <span className="option-letter" aria-hidden="true">{'ABCD'[position]}</span>
                <span><QuestionText text={option} /></span>
              </label>
            ))}
          </fieldset>
          <div className="question-tools">
            <button
              type="button" className="secondary-button" aria-pressed={question.marked_for_review} disabled={locked}
              onClick={() => void save({ selected_index: question.selected_index, marked_for_review: !question.marked_for_review })}
            ><Flag size={16} aria-hidden="true" /> {question.marked_for_review ? 'Marked for review' : 'Mark for review'}</button>
            <button
              type="button" className="secondary-button" disabled={locked || question.selected_index === null}
              onClick={() => void save({ selected_index: null, marked_for_review: question.marked_for_review })}
            >Clear answer</button>
          </div>
          <p className="save-state assessment-muted" role="status">
            {saving ? 'Saving…' : saved ? 'Saved to your account' : 'Changes save as you go'}
          </p>
          {error && <p className="form-notice notice-error" role="alert">{error}</p>}
          <div className="question-navigation">
            <button type="button" className="secondary-button" disabled={index === 0} onClick={() => visit(index - 1)}>
              <ArrowLeft size={16} aria-hidden="true" /> Previous
            </button>
            <button type="button" className="primary-button" disabled={index === questions.length - 1} onClick={() => visit(index + 1)}>
              Next <ArrowRight size={16} aria-hidden="true" />
            </button>
          </div>
        </section>

        <aside className="panel assessment-panel question-palette" aria-labelledby="palette-heading">
          <h2 id="palette-heading">Question palette</h2>
          <p className="assessment-muted section-note">{answered} answered · {unanswered} unanswered</p>
          <progress max={questions.length} value={answered} aria-label="Assessment progress" />
          <div className="palette-grid">
            {questions.map((item, position) => (
              <button
                key={item.position} type="button"
                className={`palette-button${item.selected_index === null ? '' : ' palette-answered'}`}
                aria-current={index === position ? 'step' : undefined}
                aria-label={`Question ${item.position}, ${item.selected_index === null ? 'unanswered' : 'answered'}${item.marked_for_review ? ', marked for review' : ''}`}
                onClick={() => visit(position)}
              >
                {item.position}{item.marked_for_review && <Flag size={11} className="palette-flag" aria-hidden="true" />}
              </button>
            ))}
          </div>
          <div className="palette-legend assessment-muted"><span><Check size={15} aria-hidden="true" /> Answered</span><span><Flag size={14} aria-hidden="true" /> Review</span></div>
          <button
            className="primary-button submit-assessment" type="button" disabled={saving || submitting}
            onClick={() => expired ? void submit() : dialog.current?.showModal()}
          >{submitting ? 'Submitting…' : expired ? 'Open results' : 'Submit assessment'}</button>
        </aside>
      </div>

      <dialog ref={dialog} className="readiness-dialog assessment-submit-dialog" aria-labelledby="submit-heading">
        <h2 id="submit-heading">Submit this assessment?</h2>
        <p>{answered} of {questions.length} answered. {unanswered ? `${unanswered} unanswered questions will count toward the total.` : 'You answered every question.'}</p>
        <p>Submission locks your answers and opens your score and explanations.</p>
        <div className="question-tools">
          <form method="dialog"><button className="secondary-button" type="submit">Keep working</button></form>
          <button type="button" className="primary-button" onClick={() => void submit()}>Confirm submission</button>
        </div>
      </dialog>
    </>
  )
}


function QuestionText({ text }: { text: string }) {
  // Render optional code markers as text nodes. Question content never becomes markup.
  return text.split(/(`[^`]+`)/u).map((part, index) => part.startsWith('`') && part.endsWith('`') && part.length > 2
    ? <code key={index}>{part.slice(1, -1)}</code> : part)
}
