import { ArrowLeft, LockKeyhole } from 'lucide-react'
import { lazy, Suspense, useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { accountApi } from './api/account'
import type { User } from './api/account'
import { ApiError, errorMessage } from './api/client'
import { AppShell } from './components/layout/AppShell'
import { LoadingCard } from './components/ui/primitives'
import { AuthPage, SessionStatus } from './features/auth/AuthPage'
import {
  assignedTrainingPage, staffHome, staffPages, assessmentPage, attemptPage, careerPage, dashboardPage, facultyPage, getCurrentPage, getLocationHash,
  historyPage, homePage, loginPage, pageHref, profilePage, recruitmentPage, registerPage, replaceHash, replacePage,
  resultsPage, skillGapsPage, learningPage, subscribeToNavigation,
} from './navigation'
import type { WorkspacePage } from './navigation'

const AssessmentBuilder = lazy(() => import('./features/assessments/AssessmentBuilder').then((module) => ({ default: module.AssessmentBuilder })))
const AttemptPage = lazy(() => import('./features/assessments/AttemptPage').then((module) => ({ default: module.AttemptPage })))
const HistoryPage = lazy(() => import('./features/assessments/HistoryPage').then((module) => ({ default: module.HistoryPage })))
const ResultsPage = lazy(() => import('./features/assessments/ResultsPage').then((module) => ({ default: module.ResultsPage })))
const SkillGaps = lazy(() => import('./features/intelligence/SkillGaps').then((module) => ({ default: module.SkillGaps })))
const CareerAlignment = lazy(() => import('./features/intelligence/CareerAlignment').then((module) => ({ default: module.CareerAlignment })))
const LearningPlan = lazy(() => import('./features/intelligence/LearningPlan').then((module) => ({ default: module.LearningPlan })))
const FacultyWorkspace = lazy(() => import('./features/institution/FacultyWorkspace').then((module) => ({ default: module.FacultyWorkspace })))
const AssignedTraining = lazy(() => import('./features/institution/Training').then((module) => ({ default: module.AssignedTraining })))
const Dashboard = lazy(() => import('./features/dashboard/Dashboard').then((module) => ({ default: module.Dashboard })))
const RecruitmentPage = lazy(() => import('./features/recruitment/RecruitmentPage').then((module) => ({ default: module.RecruitmentPage })))
const ProfilePage = lazy(() => import('./features/profile/ProfilePage').then((module) => ({ default: module.ProfilePage })))
const LandingPage = lazy(() => import('./features/landing/LandingPage').then((module) => ({ default: module.LandingPage })))

type Session =
  | { state: 'checking' }
  | { state: 'unavailable'; error: string }
  | { state: 'guest' }
  | { state: 'active'; user: User }

export default function App() {
  const hash = useSyncExternalStore(subscribeToNavigation, getLocationHash)
  const page = getCurrentPage(hash)
  const previousPage = useRef(hash)
  const afterLogin = useRef(pageHref(dashboardPage.id))
  const [session, setSession] = useState<Session>({ state: 'checking' })
  const [attempt, setAttempt] = useState(0)
  const [registeredEmail, setRegisteredEmail] = useState<string>()
  const isHome = page.id === homePage.id
  const isAuthPage = page.id === loginPage.id || page.id === registerPage.id

  const setUser = useCallback((user: User) => setSession({ state: 'active', user }), [])
  const updateUser = useCallback((user: User) => {
    setSession((current) => current.state === 'active' && current.user.id === user.id
      ? { state: 'active', user }
      : current)
  }, [])
  const expireSession = useCallback(() => setSession({ state: 'guest' }), [])
  const refreshSession = useCallback(() => {
    setSession({ state: 'checking' })
    setAttempt((previous) => previous + 1)
  }, [])

  useEffect(() => {
    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) refreshSession()
    }
    window.addEventListener('pageshow', onPageShow)
    return () => window.removeEventListener('pageshow', onPageShow)
  }, [refreshSession])

  useEffect(() => {
    const request = new AbortController()
    accountApi.session(request.signal).then(setUser).catch((failure: unknown) => {
      if (request.signal.aborted) return
      if (failure instanceof ApiError && failure.status === 401) expireSession()
      else setSession({ state: 'unavailable', error: errorMessage(failure) })
    })
    return () => request.abort()
  }, [attempt, expireSession, setUser])

  useEffect(() => {
    if (session.state === 'guest' && !isAuthPage && !isHome) {
      afterLogin.current = hash || pageHref(page.id)
      replacePage(loginPage.id)
    } else if (session.state === 'active' && isAuthPage) {
      const destination = getCurrentPage(afterLogin.current)
      const individual = staffPages.find((item) => item.id === destination.id)
      const permitted = destination.id === facultyPage.id || individual && (!individual.role || individual.role === session.user.role)
      replaceHash(session.user.role === 'student' || permitted ? afterLogin.current : pageHref(staffHome(session.user.role)))
      afterLogin.current = pageHref(dashboardPage.id)
    }
  }, [session, isAuthPage, isHome, page.id, hash])

  useEffect(() => {
    if (session.state === 'active' && session.user.role !== 'student' && page.id === dashboardPage.id) {
      replacePage(staffHome(session.user.role))
    }
  }, [session, page.id])

  useEffect(() => {
    document.title = isHome ? 'Skillion · Placement Readiness Intelligence' : `${page.label} | Skillion`
    if (previousPage.current === hash) return
    previousPage.current = hash
    if (isHome && new URLSearchParams(hash.split('?')[1]).has('section')) return
    window.scrollTo({ top: 0 })
    function focusHeading() {
      const heading = document.getElementById('page-heading')
      heading?.focus({ preventScroll: true })
      return Boolean(heading)
    }
    if (focusHeading()) return
    const observer = new MutationObserver(() => { if (focusHeading()) observer.disconnect() })
    observer.observe(document.getElementById('root')!, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [page, hash, isHome])

  async function signOut() {
    await accountApi.logout()
    afterLogin.current = pageHref(dashboardPage.id)
    expireSession()
    replacePage(loginPage.id)
  }

  if (isHome) {
    const role = session.state === 'active' ? session.user.role : null
    const workspace = role ? pageHref(role === 'student' ? dashboardPage.id : staffHome(role)) : undefined
    return <Suspense fallback={<LoadingCard label="Opening Skillion…" />}>
      <LandingPage workspace={workspace} section={new URLSearchParams(hash.split('?')[1]).get('section')} />
    </Suspense>
  }

  if (session.state === 'unavailable') {
    return <SessionStatus error={session.error} onRetry={refreshSession} />
  }

  if (session.state === 'guest') {
    const mode = page.id === registerPage.id ? 'register' : 'login'
    return (
      <AuthPage
        key={mode}
        mode={mode}
        registeredEmail={mode === 'login' ? registeredEmail : undefined}
        onRegistered={(email) => {
          setRegisteredEmail(email)
          replacePage(loginPage.id)
        }}
        onSignedIn={(user) => {
          setRegisteredEmail(undefined)
          setUser(user)
        }}
      />
    )
  }

  if (session.state === 'checking' || isAuthPage) return <SessionStatus />

  const student = session.user.role === 'student'
  const params = new URLSearchParams(hash.split('?')[1])
  const id = params.get('id')
  let content
  switch (page.id) {
    case dashboardPage.id:
      content = student ? <Dashboard userName={session.user.full_name} onSessionExpired={expireSession} /> : <LoadingCard />
      break
    case profilePage.id:
      content = student
        ? <ProfilePage onSessionExpired={expireSession} onUserUpdated={updateUser} />
        : <ModulePage page={profilePage} restricted="This page requires a student account." />
      break
    case assignedTrainingPage.id:
      content = student ? <AssignedTraining onSessionExpired={expireSession} /> : <ModulePage page={page} restricted="This page requires a student account." />
      break
    case facultyPage.id:
      content = student ? <ModulePage page={page} restricted="Faculty or placement officer access is required." />
        : <FacultyWorkspace title={session.user.role === 'faculty' ? 'Faculty Overview' : 'Placement Overview'} view="overview" onSessionExpired={expireSession} />
      break
    case recruitmentPage.id:
      content = student
        ? <RecruitmentPage key={hash} hash={hash} onSessionExpired={expireSession} />
        : <ModulePage page={page} restricted="This page requires a student account." />
      break
    case skillGapsPage.id:
    case careerPage.id:
    case learningPage.id:
      if (!student) content = <ModulePage page={page} restricted="This page requires a student account." />
      else if (page.id === skillGapsPage.id) content = <SkillGaps role={params.get('role') ?? undefined} topic={params.get('topic') ?? undefined} onSessionExpired={expireSession} />
      else if (page.id === careerPage.id) content = <CareerAlignment onSessionExpired={expireSession} />
      else content = <LearningPlan key={id ?? 'active'} id={id ?? undefined} onSessionExpired={expireSession} />
      break
    case assessmentPage.id:
    case historyPage.id:
    case attemptPage.id:
    case resultsPage.id:
      if (!student) content = <ModulePage page={page} restricted="This page requires a student account." />
      else if (page.id === assessmentPage.id) content = <AssessmentBuilder key={hash} practiceTopic={params.get('topic') ?? undefined} practiceDifficulty={params.get('difficulty') ?? undefined} onSessionExpired={expireSession} />
      else if (page.id === historyPage.id) content = <HistoryPage onSessionExpired={expireSession} />
      else if (!id) content = <ModulePage page={page} error="Open an attempt from Assessments or Assessment History." />
      else if (page.id === attemptPage.id) content = <AttemptPage key={id} id={id} onSessionExpired={expireSession} />
      else content = <ResultsPage key={id} id={id} onSessionExpired={expireSession} />
      break
    default: {
      const entry = staffPages.find((item) => item.id === page.id)
      content = entry && !student && (!entry.role || entry.role === session.user.role)
        ? <FacultyWorkspace key={entry.id} title={entry.label} view={entry.view} onSessionExpired={expireSession} />
        : <ModulePage page={page} restricted="This workspace requires an authorized staff role." />
    }
  }

  return <AppShell page={page} user={session.user} onSignOut={signOut}><Suspense fallback={<LoadingCard />}>{content}</Suspense></AppShell>
}

function ModuleHeading({ page }: { page: WorkspacePage }) {
  return (
    <div className="page-heading">
      <h1 id="page-heading" tabIndex={-1}>{page.label}</h1>
    </div>
  )
}

function ModulePage({ page, restricted, error }: { page: WorkspacePage; restricted?: string; error?: string }) {
  const Icon = restricted ? LockKeyhole : page.icon
  return (
    <>
      <ModuleHeading page={page} />
      <section className="panel module-placeholder" aria-labelledby="module-status">
        <span className="metric-icon violet"><Icon size={22} aria-hidden="true" /></span>
        <h2 id="module-status">{restricted ? 'Access restricted' : error ? 'Could not check access' : 'Workspace unavailable'}</h2>
        <p>{error ?? restricted ?? page.description}</p>
        <a className="text-link" href={pageHref(dashboardPage.id)}>
          <ArrowLeft size={17} aria-hidden="true" /> Back to dashboard
        </a>
      </section>
    </>
  )
}
