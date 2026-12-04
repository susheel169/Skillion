import { ArrowLeft, Save, Timer } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { recruitmentApi } from '../../api/recruitment'
import type { Interview, Rating } from '../../api/recruitment'
import { AssessmentHeading, AssessmentLoad, duration, requestError, titleCase, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { replaceHash } from '../../navigation'
import { simulationHref, useRecruitmentAction } from './shared'

export function InterviewPage({ id, onSessionExpired }: SessionAware & { id: string }) {
  const request = useCallback((signal: AbortSignal) => recruitmentApi.interview(id, signal), [id])
  const load = useAssessmentLoad(request, onSessionExpired)
  return (
    <>
      <AssessmentHeading title="Written interview practice" detail="Save written responses, then compare them with the rubric. Human review is needed to assess answer quality.">
        <a href={simulationHref(id)} className="secondary-button"><ArrowLeft size={16} aria-hidden="true" /> Simulation</a>
      </AssessmentHeading>
      {load.data
        ? <InterviewSession id={id} initial={load.data} onSessionExpired={onSessionExpired} />
        : <AssessmentLoad {...load} label="Opening interview…" />}
    </>
  )
}

function InterviewSession({ id, initial, onSessionExpired }: SessionAware & { id: string; initial: Interview }) {
  const [interview, setInterview] = useState(initial)
  if (interview.submitted) return <SelfReviewForm id={id} interview={interview} onSessionExpired={onSessionExpired} />

  return <InterviewDraft id={id} interview={interview} onSessionExpired={onSessionExpired} onSubmitted={setInterview} />
}

function InterviewDraft({
  id, interview, onSessionExpired, onSubmitted,
}: SessionAware & { id: string; interview: Interview; onSubmitted: (view: Interview) => void }) {
  const [drafts, setDrafts] = useState(() => interview.prompts.map((item) => item.answer))
  const [saved, setSaved] = useState(drafts)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const pending = useRef(false)
  const automatic = useRef(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const [clock] = useState(() => ({
    available: Date.parse(interview.deadline) - Date.parse(interview.server_now),
    start: performance.now(),
  }))
  const [seconds, setSeconds] = useState(() => Math.max(0, Math.ceil(clock.available / 1000)))

  useEffect(() => {
    const timer = window.setInterval(() => {
      setSeconds(Math.max(0, Math.ceil((clock.available - (performance.now() - clock.start)) / 1000)))
    }, 200)
    return () => window.clearInterval(timer)
  }, [clock])

  const run = useCallback(async (work: () => Promise<void>) => {
    if (pending.current) return
    pending.current = true
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (failure) {
      setError(requestError(failure, onSessionExpired))
    } finally {
      pending.current = false
      setBusy(false)
    }
  }, [onSessionExpired])

  const submitSaved = useCallback(async () => {
    dialog.current?.close()
    await run(async () => onSubmitted(await recruitmentApi.submitInterview(id)))
  }, [run, onSubmitted, id])

  useEffect(() => {
    if (seconds === 0 && !busy && !automatic.current) {
      automatic.current = true
      void submitSaved()
    }
  }, [seconds, busy, submitSaved])

  function save(index: number) {
    const answer = drafts[index].trim()
    void run(async () => {
      try {
        await recruitmentApi.saveInterview(id, interview.prompts[index].position, answer)
        setSaved((current) => current.map((value, position) => position === index ? answer : value))
      } catch (failure) {
        if (failure instanceof ApiError && failure.status === 409) {
          onSubmitted(await recruitmentApi.submitInterview(id))
          return
        }
        throw failure
      }
    })
  }

  function submitAll() {
    dialog.current?.close()
    void run(async () => {
      for (const [index, prompt] of interview.prompts.entries()) {
        const answer = drafts[index].trim()
        if (answer === saved[index]) continue
        try {
          await recruitmentApi.saveInterview(id, prompt.position, answer)
          setSaved((current) => current.map((value, position) => position === index ? answer : value))
        } catch (failure) {
          if (failure instanceof ApiError && failure.status === 409) break
          throw failure
        }
      }
      onSubmitted(await recruitmentApi.submitInterview(id))
    })
  }

  return (
    <section className="panel assessment-panel recruitment-stack">
      <div className="assessment-section-header">
        <h2>Interview prompts</h2>
        <time className={`assessment-timer${seconds <= 60 ? ' timer-warning' : ''}`} aria-label="Interview time remaining">
          <Timer size={17} aria-hidden="true" /> {duration(seconds)}
        </time>
      </div>
      <p className="assessment-muted">Use Save response to keep your work across browser refreshes. If time expires, only saved responses are submitted.</p>
      {interview.prompts.map((prompt, index) => {
        const changed = drafts[index].trim() !== saved[index]
        return (
          <article className="interview-card" key={prompt.position}>
            <p className="question-context">{titleCase(prompt.category)} · {titleCase(prompt.difficulty)}</p>
            <label htmlFor={`response-${prompt.position}`}><strong>{prompt.position}. {prompt.prompt}</strong></label>
            <textarea id={`response-${prompt.position}`} maxLength={4000} rows={4} disabled={busy || seconds === 0}
              value={drafts[index]} onChange={(event) => {
                const value = event.target.value
                setDrafts((current) => current.map((old, position) => position === index ? value : old))
              }} />
            <div className="assessment-section-header">
              <button className="secondary-button" type="button" disabled={!changed || busy || seconds === 0} onClick={() => save(index)}>
                <Save size={15} aria-hidden="true" /> Save response {prompt.position}
              </button>
              <span className="assessment-muted" role="status">
                {changed ? 'Unsaved changes' : saved[index] ? 'Response saved' : 'No response saved'} · {drafts[index].length}/4000 characters
              </span>
            </div>
          </article>
        )
      })}
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
      <button className="primary-button recruitment-start" type="button" disabled={busy}
        onClick={() => seconds === 0 ? void submitSaved() : dialog.current?.showModal()}>
        {busy ? 'Working…' : seconds === 0 ? 'Open interview review' : 'Submit written responses'}
      </button>
      <dialog ref={dialog} className="readiness-dialog" aria-labelledby="interview-confirmation">
        <h2 id="interview-confirmation">Submit written responses?</h2>
        <p>Your responses will lock and the review rubric will become available. Unanswered prompts are recorded as blank.</p>
        <div className="question-tools">
          <form method="dialog"><button className="secondary-button" type="submit">Keep writing</button></form>
          <button className="primary-button" type="button" onClick={submitAll}>Confirm interview submission</button>
        </div>
      </dialog>
    </section>
  )
}

const ratingLabels: Record<Rating, string> = { covered: 'Covered', partial: 'Partly covered', missing: 'Missing' }

function SelfReviewForm({ id, interview, onSessionExpired }: SessionAware & { id: string; interview: Interview }) {
  const [ratings, setRatings] = useState<Record<number, (Rating | '')[]>>(() => Object.fromEntries(
    interview.prompts.filter((prompt) => prompt.answer && prompt.guidance).map((prompt) => [
      prompt.position, prompt.ratings ?? prompt.guidance!.rubric.map(() => ''),
    ]),
  ))
  const { act, busy, error } = useRecruitmentAction(onSessionExpired)
  const answered = interview.prompts.filter((prompt) => prompt.answer)
  const complete = Object.values(ratings).every((items) => items.every(Boolean))

  function finish() {
    void act(async () => {
      await recruitmentApi.reviewInterview(id, answered.map(({ position }) => ({ position, ratings: ratings[position] as Rating[] })))
      replaceHash(simulationHref(id, 'report'))
    })
  }

  return (
    <section className="panel assessment-panel recruitment-stack">
      <h2>Guided interview self-review</h2>
      <p className="simulation-note">Automated response coverage: {answered.length} of {interview.prompts.length} prompts answered. Word counts describe response length. Rubric ratings come from you, and a person must evaluate answer quality.</p>
      {interview.prompts.map((prompt) => {
        const guidance = prompt.guidance
        if (!guidance) return null
        return (
          <article className="interview-card" key={prompt.position}>
            <h3>{prompt.position}. {prompt.prompt}</h3>
            <p className="assessment-muted"><strong>Your response</strong> · {prompt.words} words</p>
            <p className="interview-response">{prompt.answer || 'Unanswered'}</p>
            <p><strong>Expected concepts</strong> {guidance.concepts.join(', ')}</p>
            <p><strong>Reference guidance</strong> {guidance.reference}</p>
            <p><strong>Common mistake</strong> {guidance.common_mistake}</p>
            <p><strong>Improvement suggestion</strong> {guidance.improvement}</p>
            <fieldset className="form-fields rubric-fields" disabled={busy || interview.reviewed || !interview.review_available}>
              <legend>{prompt.answer ? 'Your rubric ratings' : 'Rubric criteria for this unanswered prompt'}</legend>
              {guidance.rubric.map((criterion, index) => {
                const fieldId = `rubric-${prompt.position}-${index}`
                return (
                  <div className="assessment-field" key={criterion}>
                    <label htmlFor={prompt.answer ? fieldId : undefined}>{criterion}</label>
                    {prompt.answer && (
                      <select id={fieldId} value={ratings[prompt.position][index]} onChange={(event) => {
                        const value = event.target.value as Rating | ''
                        setRatings((current) => ({ ...current, [prompt.position]: current[prompt.position].map((rating, i) => i === index ? value : rating) }))
                      }}>
                        <option value="">Select your rating</option>
                        {Object.entries(ratingLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </select>
                    )}
                  </div>
                )
              })}
            </fieldset>
          </article>
        )
      })}
      {error && <p className="form-notice notice-error" role="alert">{error}</p>}
      {interview.reviewed || !interview.review_available ? <a className="primary-button recruitment-start" href={simulationHref(id, 'report')}>Open final report</a> : (
        <button className="primary-button recruitment-start" type="button" disabled={busy || !complete} onClick={finish}>
          {busy ? 'Saving review…' : 'Finish interview practice'}
        </button>
      )}
    </section>
  )
}
