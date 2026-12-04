import { useCallback, useEffect, useMemo } from 'react'
import { recruitmentApi } from '../../api/recruitment'
import { replaceHash } from '../../navigation'
import { AttemptForm } from '../assessments/AttemptPage'
import { ResultsContent } from '../assessments/ResultsPage'
import { AssessmentHeading, AssessmentLoad, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { InterviewPage } from './InterviewPage'
import { RecruitmentReportPage } from './ReportPage'
import { recruitmentHome, simulationHref } from './shared'
import { RecruitmentCatalog, RecruitmentHistory, SimulationPage } from './Workspace'

export function RecruitmentPage({ hash, onSessionExpired }: SessionAware & { hash: string }) {
  const params = new URLSearchParams(hash.split('?')[1])
  const view = params.get('view')
  const id = params.get('id')
  const round = Number(params.get('round'))
  if (view === 'history') return <RecruitmentHistory onSessionExpired={onSessionExpired} />
  if (!id) return <RecruitmentCatalog templateSlug={params.get('template')} onSessionExpired={onSessionExpired} />
  if (view === 'interview') return <InterviewPage id={id} onSessionExpired={onSessionExpired} />
  if (view === 'report') return <RecruitmentReportPage id={id} onSessionExpired={onSessionExpired} />
  if ((view === 'objective' || view === 'objective-review') && (round === 1 || round === 2)) {
    return view === 'objective'
      ? <ObjectiveRunner id={id} round={round} onSessionExpired={onSessionExpired} />
      : <ObjectiveReview id={id} round={round} onSessionExpired={onSessionExpired} />
  }
  return <SimulationPage id={id} onSessionExpired={onSessionExpired} />
}

type ObjectiveProps = SessionAware & { id: string; round: 1 | 2 }

function ObjectiveRunner({ id, round, onSessionExpired }: ObjectiveProps) {
  const request = useCallback((signal: AbortSignal) => recruitmentApi.objective(id, round, signal), [id, round])
  const load = useAssessmentLoad(request, onSessionExpired)
  const href = simulationHref(id)
  const actions = useMemo(() => ({
    save: (_assessmentId: string, position: number, answer: Parameters<typeof recruitmentApi.saveObjective>[3]) =>
      recruitmentApi.saveObjective(id, round, position, answer),
    submit: () => recruitmentApi.submitObjective(id, round),
    closedHref: () => href,
    backHref: href,
    backLabel: 'Simulation',
  }), [href, id, round])

  useEffect(() => {
    if (load.data?.completed_at) replaceHash(href)
  }, [load.data?.completed_at, href])

  return load.data && !load.data.completed_at
    ? <AttemptForm initial={load.data} actions={actions} onSessionExpired={onSessionExpired} />
    : <RoundLoad {...load} href={href} />
}

function ObjectiveReview({ id, round, onSessionExpired }: ObjectiveProps) {
  const request = useCallback((signal: AbortSignal) => recruitmentApi.objectiveResult(id, round, signal), [id, round])
  const load = useAssessmentLoad(request, onSessionExpired)
  const href = simulationHref(id)
  return load.data
    ? <ResultsContent item={load.data} recruitmentHref={href} onSessionExpired={onSessionExpired} />
    : <RoundLoad {...load} href={href} />
}

function RoundLoad({ href, error, retry }: { href?: string; error: string; retry: () => void }) {
  return (
    <>
      <AssessmentHeading title="Recruitment round">
        <a href={href ?? recruitmentHome} className="secondary-button">Return to simulation</a>
      </AssessmentHeading>
      <AssessmentLoad error={error} retry={retry} label="Opening recruitment round…" />
    </>
  )
}
