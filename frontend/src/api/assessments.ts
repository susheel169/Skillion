import { apiRequest } from './client'

export type Category = 'aptitude' | 'technical'
export type Difficulty = 'easy' | 'medium' | 'hard'
export type DifficultyFilter = Difficulty | 'mixed'
export type Mode = 'practice' | 'timed'
export type QuestionCount = 10 | 20 | 30

export interface Configuration {
  category: Category
  topic: string | null
  difficulty: DifficultyFilter
  question_count: QuestionCount
  mode: Mode
}

export interface TopicAvailability {
  slug: string
  name: string
  category: Category
  counts: Record<Difficulty, number>
}

interface ActiveAttempt {
  id: string
  title: string
  mode: Mode
  started_at: string
  deadline: string | null
}

interface AttemptInfo extends ActiveAttempt {
  configuration: Configuration
  topic_name: string | null
  completed_at: string | null
}

export interface SavedAnswer {
  selected_index: number | null
  marked_for_review: boolean
}

export interface Question extends SavedAnswer {
  position: number
  prompt: string
  options: string[]
  topic_name: string
  seen_before: boolean
  difficulty: Difficulty
}

interface ReviewedQuestion extends Question {
  correct_index: number
  explanation: string
}

export interface Attempt extends AttemptInfo {
  questions: Question[]
  server_now: string
}

interface Breakdown {
  key: string
  label: string
  total: number
  correct: number
  incorrect: number
  unanswered: number
  score: number
}

interface ResultSummary {
  total: number
  correct: number
  incorrect: number
  unanswered: number
  score: number
  accuracy: number
  duration_seconds: number
  timed_out: boolean
}

export interface Result extends AttemptInfo {
  review: ReviewedQuestion[]
  result: ResultSummary & {
    topics: Breakdown[]
    difficulties: Breakdown[]
    strengths: string[]
    weaknesses: string[]
    practice_topics: string[]
  }
}

export interface HistoryEntry extends AttemptInfo {
  result: ResultSummary
}

interface History {
  entries: HistoryEntry[]
  count: number
  page: number
  page_size: number
}

export interface DashboardMetrics {
  completed: number
  evaluated_topics: number
  average_score: number | null
  average_accuracy: number | null
  categories: Record<Category, number>
  recent: HistoryEntry[]
  daily_scores: Array<{ day: string; score: number }>
}

export interface Catalog {
  topics: TopicAvailability[]
  active: ActiveAttempt[]
  seconds_per_question: number
}

const root = '/assessments'
const attemptPath = (id: string) => `${root}/attempts/${encodeURIComponent(id)}`

export const assessmentApi = {
  catalog: (signal: AbortSignal) => apiRequest<Catalog>(`${root}/catalog`, { signal }),
  dashboard: (signal: AbortSignal) => apiRequest<DashboardMetrics>(`${root}/dashboard`, { signal }),
  history: (params: URLSearchParams, signal: AbortSignal) =>
    apiRequest<History>(`${root}/history?${params}`, { signal }),
  start: (body: Configuration) => apiRequest<Attempt>(`${root}/attempts`, { method: 'POST', body }),
  load: (id: string, signal: AbortSignal) => apiRequest<Attempt>(attemptPath(id), { signal }),
  save: (id: string, position: number, body: SavedAnswer) =>
    apiRequest<void>(`${attemptPath(id)}/answers/${position}`, { method: 'PUT', body }),
  submit: (id: string) => apiRequest<Result>(`${attemptPath(id)}/submit`, { method: 'POST' }),
  result: (id: string, signal: AbortSignal) => apiRequest<Result>(`${attemptPath(id)}/result`, { signal }),
  retake: (id: string) => apiRequest<Attempt>(`${attemptPath(id)}/retake`, { method: 'POST' }),
}
