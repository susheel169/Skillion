import { apiRequest } from './client'
import type { Attempt, Difficulty, HistoryEntry, Result, SavedAnswer } from './assessments'

export const statuses = ['not_started', 'in_progress', 'qualified', 'eliminated', 'awaiting_self_review', 'completed', 'abandoned'] as const
export type SimulationStatus = typeof statuses[number]
export type Rating = 'covered' | 'partial' | 'missing'

export interface RoundConfig {
  kind: 'aptitude' | 'technical' | 'interview'
  title: string
  count: number
  minutes: number
  cutoff: number | null
  criteria: string
  allocations: { topic: string; difficulty: Difficulty; count: number }[]
  interview_categories: string[]
}

export interface Template {
  slug: string
  title: string
  role: string
  description: string
  difficulty: Difficulty
  technical_topics: string[]
  rounds: RoundConfig[]
}

export interface SimulationSummary {
  id: string
  title: string
  role: string
  status: SimulationStatus
  started_at: string
  finished_at: string | null
  attempted: number
  qualified: number
}

export interface Simulation extends SimulationSummary {
  template: Template
  rounds: {
    position: number
    assessment_id: string | null
    started_at: string
    deadline: string
    finished_at: string | null
    score: number | null
    qualified: boolean | null
    cancelled: boolean
  }[]
}

interface Guidance {
  concepts: string[]
  reference: string
  rubric: string[]
  common_mistake: string
  improvement: string
}

export interface Interview {
  prompts: {
    position: number
    prompt: string
    category: string
    difficulty: Difficulty
    answer: string
    words: number
    guidance?: Guidance
    ratings?: Rating[]
  }[]
  deadline: string
  server_now: string
  submitted: boolean
  reviewed: boolean
  review_available: boolean
}

export interface TopicEvidence {
  key: string
  label: string
  correct: number
  incorrect: number
  unanswered: number
  total: number
  accuracy: number | null
  score: number
  evidence: 'strong' | 'revision' | 'mixed' | 'insufficient'
}

export interface RecruitmentReport {
  summary: SimulationSummary
  template: Template
  objective_rounds: {
    position: number
    title: string
    cutoff: number
    qualified: boolean
    assessment: HistoryEntry
  }[]
  failure: {
    position: number
    score: number
    cutoff: number
    shortfall: number
    time_seconds: number
    available_seconds: number
    timed_out: boolean
    correct: number
    incorrect: number
    unanswered: number
    topics: TopicEvidence[]
    difficulties: { key: string; label: string; total: number; correct: number; incorrect: number; unanswered: number; score: number }[]
    revisions: { position: number; outcome: string; topic: string; prompt: string }[]
  } | null
  interview: {
    submitted: boolean
    reviewed: boolean
    answered: number
    expected: number
    timed_out: boolean
    self_ratings: Record<Rating, number> | null
  }
  topics: TopicEvidence[]
  priority_topics: TopicEvidence[]
  elapsed_seconds: number
}

interface History {
  entries: SimulationSummary[]
  count: number
  page: number
  page_size: number
}

export interface RecruitmentMetrics {
  attempted: number
  completed: number
  objective_qualified: number
  recent: SimulationSummary[]
}

const root = '/recruitment'
const simulation = (id: string) => `${root}/simulations/${encodeURIComponent(id)}`
const objective = (id: string, round: number) => `${simulation(id)}/objective/${round}`
const post = <T>(path: string, body?: unknown) => apiRequest<T>(path, { method: 'POST', body })
const put = (path: string, body: unknown) => apiRequest<void>(path, { method: 'PUT', body })

export const recruitmentApi = {
  templates: (signal: AbortSignal) => apiRequest<Template[]>(`${root}/templates`, { signal }),
  dashboard: (signal: AbortSignal) => apiRequest<RecruitmentMetrics>(`${root}/dashboard`, { signal }),
  history: (query: URLSearchParams, signal: AbortSignal) => apiRequest<History>(`${root}/history?${query}`, { signal }),
  create: (template: string, request_id: string) => post<Simulation>(`${root}/simulations`, { template, request_id }),
  simulation: (id: string, signal: AbortSignal) => apiRequest<Simulation>(simulation(id), { signal }),
  startRound: (id: string, position: number) => post<Simulation>(`${simulation(id)}/rounds/${position}/start`),
  objective: (id: string, round: number, signal: AbortSignal) => apiRequest<Attempt>(objective(id, round), { signal }),
  saveObjective: (id: string, round: number, position: number, update: SavedAnswer) =>
    put(`${objective(id, round)}/answers/${position}`, update),
  submitObjective: (id: string, round: number) => post<Simulation>(`${objective(id, round)}/submit`),
  objectiveResult: (id: string, round: number, signal: AbortSignal) => apiRequest<Result>(`${objective(id, round)}/result`, { signal }),
  interview: (id: string, signal: AbortSignal) => apiRequest<Interview>(`${simulation(id)}/interview`, { signal }),
  saveInterview: (id: string, position: number, answer: string) => put(`${simulation(id)}/interview/answers/${position}`, { answer }),
  submitInterview: (id: string) => post<Interview>(`${simulation(id)}/interview/submit`),
  reviewInterview: (id: string, items: { position: number; ratings: Rating[] }[]) =>
    post<Simulation>(`${simulation(id)}/interview/review`, { items }),
  abandon: (id: string) => post<Simulation>(`${simulation(id)}/abandon`),
  restart: (id: string) => post<Simulation>(`${simulation(id)}/restart`),
  report: (id: string, signal: AbortSignal) => apiRequest<RecruitmentReport>(`${simulation(id)}/report`, { signal }),
}

export const statusLabel: Record<SimulationStatus, string> = {
  not_started: 'Not started',
  in_progress: 'In progress',
  qualified: 'Qualified for next round',
  eliminated: 'Eliminated',
  awaiting_self_review: 'Awaiting interview self-review',
  completed: 'Completed',
  abandoned: 'Abandoned',
}

export function isTerminal(status: SimulationStatus) {
  return status === 'eliminated' || status === 'completed' || status === 'abandoned'
}
