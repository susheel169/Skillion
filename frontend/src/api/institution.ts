import type { Attempt } from './assessments'
import type { Readiness } from './intelligence'
import { apiRequest } from './client'

export interface Cohort {
  id: string
  institution_id: string
  institution: string
  department_id: string
  department: string
  year: number
  individual: boolean
  training: boolean
}

export interface Metric {
  section: string
  group: string
  metric: string
  value: number | null
  unit: string
  denominator: number | null
  definition: string
  category: string | null
  role: string | null
  version: number | null
  template: string | null
  sufficiency: string | null
}
export interface Report {
  cohort_id: string
  period: string
  through: string
  algorithm: string
  minimum: number
  state: 'published' | 'empty' | 'unpublished' | 'suppressed' | 'roster_changed' | 'capacity'
  rows: Metric[]
  priorities: { topic: string; role: string | null; version: number | null; category: string | null; priority: number; difficulty: string; format: string; evidence: string; objective: string; limitation: string }[]
}

export interface Learner {
  id: string
  name: string
  roll: string
  role: string
  coverage: number
  sufficiency: boolean
  band: string | null
  assessed: number
  rounds: number
  qualified: number
  verified: number
  manual: number
  last: string | null
}
export interface Summary extends Learner {
  preparation: Readiness
  recent: { completed_at: string; score: number }[]
  objective: { stage: string; completed_at: string; score: number; cutoff: number; qualified: boolean }[]
  training: { title: string; completion: string }[]
}

export interface TrainingConfig {
  title: string
  description: string
  topic: string
  kind: 'diagnostic' | 'practice' | 'timed' | 'workshop' | 'mock_prep'
  difficulty: 'easy' | 'medium' | 'hard' | 'mixed'
  starts: string
  due: string
  minutes: number
}
export type TrainingStatus = 'draft' | 'published' | 'completed' | 'archived' | 'cancelled'
export interface Initiative extends TrainingConfig {
  id: string
  cohort_id: string
  status: TrainingStatus
}
export interface Assigned extends Initiative {
  assignment: string
  attempt: string | null
  participation: 'self_reported' | 'verified' | 'started' | 'assigned'
  score: number | null
}
export interface TrainingReport extends Initiative {
  participation: { state: string; assigned: number | null; started: number | null; verified: number | null; self_reported: number | null; completion_rate: number | null }
  comparison: { state: string; sample: number | null; before?: number; after?: number; questions?: number; algorithm?: string; baseline?: string }
}

const base = '/institutional'
const scope = (id: string) => `${base}/cohorts/${encodeURIComponent(id)}`
const training = (id: string, initiative?: string) => `${scope(id)}/training${initiative ? `/${encodeURIComponent(initiative)}` : ''}`
const query = (values: Record<string, string>) => new URLSearchParams(values).toString()
const period = (date: string) => date ? `?period=${date}-01` : ''

export const institutional = {
  cohorts: (signal: AbortSignal) => apiRequest<Cohort[]>(`${base}/cohorts`, { signal }),
  overview: (id: string, month: string, signal: AbortSignal) =>
    apiRequest<{ period: string; cohorts: (Cohort & { state: Report['state']; through: string | null; metrics: Record<string, Metric> })[] }>(
      `${base}/institutions/${encodeURIComponent(id)}/overview${period(month)}`, { signal }),
  topics: (signal: AbortSignal) => apiRequest<{ slug: string; name: string }[]>(`${base}/topics`, { signal }),
  membership: (signal: AbortSignal) => apiRequest<{ institution: string; department: string; year: number; roll: string; summary_access: string[] } | null>(`${base}/membership`, { signal }),
  report: (id: string, month: string, signal: AbortSignal) => apiRequest<Report>(`${scope(id)}/report${period(month)}`, { signal }),
  publish: (id: string, month: string) => apiRequest<Report>(`${scope(id)}/report${period(month)}`, { method: 'POST' }),
  exportUrl: (id: string, args: Record<string, string>) => `/api/v1${scope(id)}/export?${query(args)}`,
  students: (id: string, page: number, search: string, sort: string, signal: AbortSignal) =>
    apiRequest<{ total: number; page: number; students: Learner[] }>(`${scope(id)}/students?${query({page: String(page), search, sort})}`, { signal }),
  individual: (id: string, student: string, signal: AbortSignal) =>
    apiRequest<Summary>(`${scope(id)}/students/${encodeURIComponent(student)}`, { signal }),
  initiatives: (id: string, page: number, signal: AbortSignal) => apiRequest<Initiative[]>(`${training(id)}?page=${page}`, { signal }),
  create: (id: string, body: TrainingConfig) => apiRequest<Initiative>(training(id), { method: 'POST', body }),
  update: (id: string, initiative: string, body: TrainingConfig) => apiRequest<Initiative>(`${training(id, initiative)}/configuration`, { method: 'PUT', body }),
  status: (id: string, initiative: string, status: Exclude<TrainingStatus, 'draft'>) =>
    apiRequest<Initiative>(training(id, initiative), { method: 'PUT', body: { status } }),
  assign: (id: string, initiative: string) => apiRequest<void>(`${training(id, initiative)}/assign`, { method: 'POST' }),
  trainingReport: (id: string, initiative: string, signal: AbortSignal) => apiRequest<TrainingReport>(`${training(id, initiative)}/report`, { signal }),
  trainingExportUrl: (id: string, initiative: string) => `/api/v1${training(id, initiative)}/export`,
  assigned: (signal: AbortSignal) => apiRequest<Assigned[]>(`${base}/assigned-training`, { signal }),
  start: (id: string) => apiRequest<Attempt>(`${base}/assigned-training/${encodeURIComponent(id)}/start`, { method: 'POST' }),
  complete: (id: string) => apiRequest<void>(`${base}/assigned-training/${encodeURIComponent(id)}/complete`, { method: 'POST' }),
}
