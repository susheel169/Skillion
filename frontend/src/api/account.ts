import { apiRequest } from './client'

export type UserRole = 'student' | 'faculty' | 'placement_officer'

export interface User {
  id: string
  email: string
  full_name: string
  role: UserRole
}

interface Credentials {
  email: string
  password: string
}

interface Registration extends Credentials {
  full_name: string
}

export interface ProfileFields {
  roll_number: string | null
  college: string | null
  department: string | null
  graduation_year: number | null
  cgpa: string | null
  preferred_languages: string[]
  technical_skills: string[]
  target_job_roles: string[]
}

export interface StudentProfile extends ProfileFields {
  user: User
  created_at: string
  updated_at: string
}

export interface ProfileUpdate extends ProfileFields {
  full_name: string
  email: string
  current_password?: string
}

export const accountApi = {
  session: (signal: AbortSignal) => apiRequest<User>('/auth/me', { signal }),
  register: (body: Registration) => apiRequest<User>('/auth/register', { method: 'POST', body }),
  login: (body: Credentials) => apiRequest<User>('/auth/login', { method: 'POST', body }),
  logout: () => apiRequest<void>('/auth/logout', { method: 'POST' }),
  profile: (signal: AbortSignal) => apiRequest<StudentProfile>('/students/me', { signal }),
  saveProfile: (body: ProfileUpdate) =>
    apiRequest<StudentProfile>('/students/me', { method: 'PUT', body }),
  analyticsAccess: (signal: AbortSignal) =>
    apiRequest<{ allowed: true }>('/faculty/analytics/access', { signal }),
}

export const roleLabels: Record<UserRole, string> = {
  student: 'Student',
  faculty: 'Faculty',
  placement_officer: 'Placement Officer',
}
