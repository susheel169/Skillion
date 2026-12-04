import {
  BookOpen,
  ChartNoAxesColumnIncreasing,
  CircleUserRound,
  Compass,
  ClipboardList,
  History,
  House,
  LayoutGrid,
  LogIn,
  MessagesSquare,
  UserPlus,
  UsersRound,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

export interface WorkspacePage {
  id: string
  label: string
  icon: LucideIcon
  description?: string
}

export const homePage = { id: 'home', label: 'Placement Readiness Intelligence', icon: House } satisfies WorkspacePage

export const dashboardPage = {
  id: 'dashboard',
  label: 'Dashboard',
  icon: LayoutGrid,
} satisfies WorkspacePage

export const assessmentPage = { id: 'assessments', label: 'Assessments', icon: ClipboardList } satisfies WorkspacePage
export const historyPage = { id: 'assessment-history', label: 'Assessment History', icon: History } satisfies WorkspacePage
export const attemptPage = { id: 'assessment-attempt', label: 'Assessment Attempt', icon: ClipboardList } satisfies WorkspacePage
export const resultsPage = { id: 'assessment-result', label: 'Assessment Results', icon: ClipboardList } satisfies WorkspacePage

export const recruitmentPage = { id: 'mock-rounds', label: 'Mock Rounds', icon: MessagesSquare } satisfies WorkspacePage

export const skillGapsPage = { id: 'skill-gaps', label: 'Skill Gaps', icon: ChartNoAxesColumnIncreasing } satisfies WorkspacePage
export const careerPage = { id: 'career-alignment', label: 'Career Alignment', icon: Compass } satisfies WorkspacePage
export const learningPage = { id: 'learning-plan', label: 'Learning Plan', icon: BookOpen } satisfies WorkspacePage

export const assignedTrainingPage = { id: 'assigned-training', label: 'Assigned Training', icon: BookOpen } satisfies WorkspacePage

export const staffPages = [
  { id: 'faculty-overview', label: 'Faculty Overview', icon: LayoutGrid, view: 'overview', role: 'faculty' },
  { id: 'placement-overview', label: 'Placement Overview', icon: LayoutGrid, view: 'overview', role: 'placement_officer' },
  { id: 'assigned-cohorts', label: 'Assigned Cohorts', icon: UsersRound, view: 'cohorts', role: 'faculty' },
  { id: 'department-analytics', label: 'Department and Batch Analytics', icon: UsersRound, view: 'cohorts', role: 'placement_officer' },
  { id: 'student-preparation', label: 'Student Preparation', icon: CircleUserRound, view: 'students' },
  { id: 'readiness-analytics', label: 'Readiness Analytics', icon: ChartNoAxesColumnIncreasing, view: 'readiness', role: 'placement_officer' },
  { id: 'skill-gap-analytics', label: 'Skill Gap Analytics', icon: ChartNoAxesColumnIncreasing, view: 'topics' },
  { id: 'recruitment-analytics', label: 'Recruitment Analytics', icon: MessagesSquare, view: 'recruitment' },
  { id: 'training-initiatives', label: 'Training Initiatives', icon: BookOpen, view: 'training', role: 'faculty' },
  { id: 'training-management', label: 'Training Management', icon: BookOpen, view: 'training', role: 'placement_officer' },
  { id: 'institutional-reports', label: 'Reports', icon: ClipboardList, view: 'reports' },
]

export const staffHome = (role: string) => role === 'faculty' ? 'faculty-overview' : 'placement-overview'

export const preparationPages = [
  assessmentPage, historyPage, recruitmentPage, skillGapsPage, careerPage, learningPage, assignedTrainingPage,
] satisfies WorkspacePage[]

export const facultyPage = {
  id: 'faculty-analytics',
  label: 'Faculty Analytics',
  icon: UsersRound,
  description: 'This module will give authorized faculty and placement officers cohort-level readiness insights.',
} satisfies WorkspacePage

export const profilePage = {
  id: 'profile',
  label: 'Student Profile',
  icon: CircleUserRound,
} satisfies WorkspacePage

export const loginPage = { id: 'login', label: 'Sign in', icon: LogIn } satisfies WorkspacePage
export const registerPage = { id: 'register', label: 'Register', icon: UserPlus } satisfies WorkspacePage

const pages = [homePage, dashboardPage, ...preparationPages, ...staffPages, attemptPage, resultsPage, facultyPage, profilePage, loginPage, registerPage]

export function getLocationHash() {
  return window.location.hash
}

export function getCurrentPage(hash: string): WorkspacePage {
  return pages.find((page) => hash.split('?')[0] === pageHref(page.id)) ?? homePage
}

export function pageHref(id: string) {
  return `#/${id}`
}

export function replacePage(id: string) {
  replaceHash(pageHref(id))
}

export function replaceHash(hash: string) {
  if (window.location.hash !== hash) {
    window.history.replaceState(null, '', hash)
    window.dispatchEvent(new HashChangeEvent('hashchange'))
  }
}

export function subscribeToNavigation(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}
