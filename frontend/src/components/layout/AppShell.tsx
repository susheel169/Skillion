import { ChevronDown, ChevronRight, LoaderCircle, LogOut, Menu, PanelLeftClose, PanelLeftOpen, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { roleLabels } from '../../api/account'
import type { User } from '../../api/account'
import { errorMessage } from '../../api/client'
import { assessmentPage, careerPage, dashboardPage, historyPage, learningPage, assignedTrainingPage, pageHref,
  profilePage, recruitmentPage, skillGapsPage, staffHome, staffPages } from '../../navigation'
import type { WorkspacePage } from '../../navigation'
import { Brand, IconButton } from '../ui/primitives'
import { Popover, ThemeControl } from '../ui/Popover'

interface AppShellProps {
  page: WorkspacePage
  user: User
  onSignOut: () => Promise<void>
  children: ReactNode
}

const studentGroups = [
  { label: 'Workspace', pages: [dashboardPage] },
  { label: 'Practice', pages: [assessmentPage, historyPage, recruitmentPage] },
  { label: 'Development', pages: [skillGapsPage, careerPage, learningPage, assignedTrainingPage] },
]
const collapseKey = 'skillion.sidebar'

function savedCollapse() {
  try { return localStorage.getItem(collapseKey) === 'compact' } catch { return false }
}

function Navigation({ page, groups, onNavigate }: { page: string; groups: { label: string; pages: WorkspacePage[] }[]; onNavigate?: () => void }) {
  return <nav aria-label="Workspace">
    {groups.map((group) => <div className="nav-group" key={group.label}>
      <p>{group.label}</p>
      <ul>{group.pages.map(({ id, label, icon: Icon }) => <li key={id}>
        <a className="nav-link" href={pageHref(id)} title={label} aria-current={page === id ? 'page' : undefined} onClick={onNavigate}>
          <Icon size={18} aria-hidden="true" /><span>{label}</span>
        </a>
      </li>)}</ul>
    </div>)}
  </nav>
}

export function AppShell({ page, user, onSignOut, children }: AppShellProps) {
  const [compact, setCompact] = useState(savedCollapse)
  const [menuOpen, setMenuOpen] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [signOutError, setSignOutError] = useState('')
  const drawer = useRef<HTMLDialogElement>(null)
  const opener = useRef<HTMLButtonElement>(null)
  const navigating = useRef(false)
  const isStudent = user.role === 'student'
  const home = pageHref(isStudent ? dashboardPage.id : staffHome(user.role))
  const groups = isStudent ? studentGroups : [{ label: 'Institutional workspace', pages: staffPages.filter((item) => !item.role || item.role === user.role) }]
  const initials = user.full_name.trim().split(/\s+/u).slice(0, 2).map((part) => Array.from(part)[0]).join('').toUpperCase()
  const RailIcon = compact ? PanelLeftOpen : PanelLeftClose

  useEffect(() => {
    const width = window.matchMedia('(max-width: 900px)')
    function closeIfDesktop() { if (!width.matches) drawer.current?.close() }
    width.addEventListener('change', closeIfDesktop)
    return () => width.removeEventListener('change', closeIfDesktop)
  }, [])

  async function signOut() {
    if (signingOut) return
    setSignOutError('')
    setSigningOut(true)
    try { await onSignOut() }
    catch (failure) { setSignOutError(errorMessage(failure)) }
    finally { setSigningOut(false) }
  }

  function openDrawer() {
    if (!drawer.current || drawer.current.open) return
    navigating.current = false
    drawer.current.showModal()
    setMenuOpen(true)
    const target = drawer.current.querySelector<HTMLElement>('[aria-current="page"]')
      ?? drawer.current.querySelector<HTMLElement>('.nav-link')
    target?.focus()
  }

  function selectDestination() {
    navigating.current = true
    drawer.current?.close()
  }

  function closedDrawer() {
    setMenuOpen(false)
    if (!navigating.current) opener.current?.focus()
    else requestAnimationFrame(() => document.getElementById('page-heading')?.focus())
  }

  function toggleRail() {
    const next = !compact
    setCompact(next)
    try { localStorage.setItem(collapseKey, next ? 'compact' : 'expanded') } catch { /* Use the current layout. */ }
  }

  return <div className={`app-shell${compact ? ' sidebar-condensed' : ''}`}>
    <a className="skip-link" href="#main-content" onClick={(event) => { event.preventDefault(); document.getElementById('main-content')?.focus() }}>Skip to content</a>
    <aside className="sidebar">
      <div className="sidebar-brand"><Brand href={home} /></div>
      <Navigation page={page.id} groups={groups} />
      <div className="sidebar-footer">
        <button className="nav-link rail-button" type="button" title={compact ? 'Expand sidebar' : 'Collapse sidebar'} aria-label={compact ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggleRail}>
          <RailIcon size={18} aria-hidden="true" /><span>{compact ? 'Expand sidebar' : 'Collapse sidebar'}</span>
        </button>
      </div>
    </aside>
    <dialog ref={drawer} className="mobile-drawer" id="workspace-navigation" aria-label="Workspace navigation" onClose={closedDrawer} onClick={(event) => {
      if (event.target === event.currentTarget) {
        const bounds = event.currentTarget.getBoundingClientRect()
        if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) drawer.current?.close()
      }
    }}>
      <div className="sidebar-brand">
        <div onClick={selectDestination}><Brand href={home} /></div>
        <IconButton label="Close navigation" onClick={() => drawer.current?.close()}><X size={18} aria-hidden="true" /></IconButton>
      </div>
      <Navigation page={page.id} groups={groups} onNavigate={selectDestination} />
    </dialog>
    <div className="workspace">
      <header className="topbar">
        <div className="topbar-left">
          <IconButton label="Open navigation" className="menu-button" ref={opener} aria-controls="workspace-navigation" aria-expanded={menuOpen} onClick={openDrawer}><Menu size={19} aria-hidden="true" /></IconButton>
          <nav className="breadcrumb" aria-label="Breadcrumb">
            <a className="breadcrumb-context" href={home}>{isStudent ? 'Student workspace' : 'Institutional workspace'}</a>
            <ChevronRight size={14} aria-hidden="true" />
            <span className="breadcrumb-current" aria-current="page">{page.label}</span>
          </nav>
        </div>
        <div className="account-actions">
          <ThemeControl />
          <Popover label="Account menu" className="account-trigger" trigger={<>
            <span className="account-avatar" aria-hidden="true">{initials || 'S'}</span><ChevronDown size={13} aria-hidden="true" />
          </>}>
            {(close) => <>
              <div className="profile-menu-name"><strong>{user.full_name}</strong><small>{roleLabels[user.role]}</small></div>
              {isStudent && <a className="popover-action" href={pageHref(profilePage.id)} onClick={close}><profilePage.icon size={17} aria-hidden="true" /> Student Profile</a>}
              <a className="popover-action" href={pageHref('home')} onClick={close}>Product home</a>
            </>}
          </Popover>
          {isStudent && <a className="icon-button profile-shortcut" href={pageHref(profilePage.id)} aria-current={page.id === profilePage.id ? 'page' : undefined} aria-label="Student Profile" title="Student Profile"><profilePage.icon size={18} aria-hidden="true" /></a>}
          <IconButton label="Sign out" disabled={signingOut} onClick={() => void signOut()}>
            {signingOut ? <LoaderCircle size={17} className="spinner" aria-hidden="true" /> : <LogOut size={17} aria-hidden="true" />}
          </IconButton>
        </div>
      </header>
      {signOutError && <p className="form-notice notice-error shell-notice" role="alert">{signOutError}</p>}
      <main className="main-content" id="main-content" tabIndex={-1}>{children}</main>
    </div>
  </div>
}
