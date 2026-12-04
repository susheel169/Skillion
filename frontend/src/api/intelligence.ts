import type { Attempt, Difficulty, DifficultyFilter, Mode, QuestionCount } from './assessments'
import { apiRequest } from './client'

export interface Role {
  slug: string
  title: string
  version: number
  rationale: string
  unmeasured: string[]
}

export interface Tally {
  correct: number
  incorrect: number
  unanswered: number
  total: number
}

export interface TopicEvidence {
  topic: string
  label: string
  counts: Tally
  proficiency: number | null
  weighted_accuracy: number | null
  latest_at: string | null
  sufficiency: 'none' | 'limited' | 'moderate' | 'stronger'
  recency: 'none' | 'recent' | 'older'
  difficulties: Record<Difficulty, Tally>
  difficulty_accuracy: Record<Difficulty, number | null>
  difficulty_diversity: number
  quality_notes: string[]
  practice: number
  timed: number
  standalone: number
  recruitment: number
  repeated_exposures: number
  improved: number
  declined: number
}

export type CompetencyStatus = 'benchmark_met' | 'improvement' | 'significant_improvement' | 'insufficient' | 'not_assessed'

export interface Competency {
  topic: TopicEvidence
  weight: number
  target: number
  core: boolean
  critical: boolean
  minimum_questions: number
  remaining: number
  eligible: boolean
  gap: number | null
  priority: number | null
  attainment: number | null
  weighted_attainment: number | null
  contribution: number | null
  status: CompetencyStatus
}

export interface Readiness {
  role: Role
  index: number | null
  band: string | null
  coverage: number
  eligible_weight: number
  eligible_questions: number
  missing_critical: string[]
  gates: ('coverage' | 'critical_topics' | 'distinct_questions')[]
  competencies: Competency[]
  calculated_at: string
  algorithm_version: string
  window_days: number
  half_life_days: number
  minimum_coverage: number
  minimum_role_questions: number
  difficulty_weights: Record<Difficulty, number>
}

export interface PracticeSpec {
  topic: string
  difficulty: DifficultyFilter
  count: QuestionCount
  mode: Mode
}

export type TaskKind = 'diagnostic' | 'concept_revision' | 'targeted_practice' | 'timed_practice' | 'recruitment_prep' | 'interview_practice' | 'review_errors'

export interface Recommendation {
  topic: string
  label: string
  kind: TaskKind
  priority: number
  objective: string
  reason: string
  criteria: string
  minutes: number
  practice: PracticeSpec | null
  available: number | null
  unseen: number | null
  resource: { summary: string; exercise: string; title: string | null; url: string | null } | null
  review: { attempt_id: string; simulation_id: string | null; round_position: 1 | 2 | null } | null
  simulation_template: string | null
}

export interface ObjectiveMetrics {
  rounds: number
  qualified: number
  rate: number | null
  timed_distinct: number
  timed_correct: number
  timed_score: number | null
  latest_score: number | null
  latest_cutoff: number | null
  latest_qualified: boolean | null
  latest_simulation: string | null
  interview_submitted: number
  interview_self_reviewed: number
}

export interface Progress {
  manual: number
  verified: number
  pending: number
  total: number
}

interface Roles { primary_role: string; roles: Role[] }
export interface Alignment { readiness: Readiness; suggestions: Recommendation[] }
export interface Overview extends Alignment {
  primary_role: string
  assessed_topics: number
  excluded_attempts: number
  objective: ObjectiveMetrics
  progress: Progress
}
interface TopicDetail {
  estimate: TopicEvidence
  history: { attempt_id: string; completed_at: string; source: 'standalone' | 'recruitment'; mode: Mode; counts: Tally }[]
}
export type Weeks = 4 | 8 | 12
interface History {
  role: Role
  algorithm_version: string
  policy_key: string
  points: { calculated_at: string; coverage: number; index: number | null }[]
}
export type PlanDuration = 7 | 14 | 30
export interface PlanOptions {
  request_id: string
  role: string
  minutes_per_day: number
  duration_days: PlanDuration
  study_days: number[]
  start_on?: string
}
export interface Task {
  id: string
  scheduled_on: string
  minutes: number
  task: Recommendation
  completed_at: string | null
  completion: 'manual' | 'verified' | null
  attempt_id: string | null
}
interface PlanSummary {
  id: string
  role: Role
  start_on: string
  end_on: string
  duration_days: PlanDuration
  minutes_per_day: number
  study_days: number[]
  archived_at: string | null
  progress: Progress
}
export interface LearningPlan extends PlanSummary { tasks: Task[] }
interface Plans { selected: LearningPlan | null; history: PlanSummary[] }

const prefix = '/intelligence'
const query = (name: string, value?: string) => value ? `?${new URLSearchParams({ [name]: value })}` : ''

export const intelligenceApi = {
  roles: (signal: AbortSignal) => apiRequest<Roles>(`${prefix}/roles`, { signal }),
  target: (role: string) => apiRequest<Readiness>(`${prefix}/target-role`, { method: 'PUT', body: { role } }),
  dashboard: (signal: AbortSignal) => apiRequest<Overview>(`${prefix}/summary`, { signal }),
  summary: (role: string | undefined, signal: AbortSignal) => apiRequest<Overview>(`${prefix}/summary${query('role', role)}`, { signal }),
  compare: (signal: AbortSignal) => apiRequest<{ primary_role: string; roles: Alignment[] }>(`${prefix}/comparison`, { signal }),
  topic: (topic: string, signal: AbortSignal) => apiRequest<TopicDetail>(`${prefix}/topics/${encodeURIComponent(topic)}`, { signal }),
  adaptive: (topic: string, signal: AbortSignal) => apiRequest<Recommendation>(`${prefix}/adaptive/${encodeURIComponent(topic)}`, { signal }),
  start: (spec: PracticeSpec, request_id: string) =>
    apiRequest<Attempt>(`${prefix}/adaptive/attempts`, { method: 'POST', body: { spec, request_id } }),
  history: (weeks: Weeks, role: string, signal: AbortSignal) =>
    apiRequest<History>(`${prefix}/history?${new URLSearchParams({ weeks: String(weeks), role })}`, { signal }),
  plans: (planId: string | undefined, signal: AbortSignal) =>
    apiRequest<Plans>(`${prefix}/learning-plans${query('plan_id', planId)}`, { signal }),
  createPlan: (options: PlanOptions) => apiRequest<LearningPlan>(`${prefix}/learning-plans`, { method: 'POST', body: options }),
  move: (id: string, scheduled_on: string) =>
    apiRequest<Task>(`${prefix}/learning-tasks/${encodeURIComponent(id)}/schedule`, { method: 'PUT', body: { scheduled_on } }),
  complete: (id: string) => apiRequest<Task>(`${prefix}/learning-tasks/${encodeURIComponent(id)}/complete`, { method: 'POST' }),
  startTask: (id: string) => apiRequest<Attempt>(`${prefix}/learning-tasks/${encodeURIComponent(id)}/start`, { method: 'POST' }),
}
