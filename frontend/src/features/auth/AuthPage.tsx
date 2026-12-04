import { ArrowRight, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { accountApi } from '../../api/account'
import type { User } from '../../api/account'
import { ApiError, errorMessage } from '../../api/client'
import { Brand } from '../../components/ui/primitives'
import { ThemeControl } from '../../components/ui/Popover'
import { InputField } from '../../components/forms/InputField'
import { loginPage, pageHref, registerPage } from '../../navigation'

interface AuthPageProps {
  mode: 'login' | 'register'
  registeredEmail?: string
  onRegistered: (email: string) => void
  onSignedIn: (user: User) => void
}

function AccountLayout({ children }: { children: ReactNode }) {
  return (
    <div className="auth-layout">
      <header className="auth-top"><Brand /><ThemeControl /></header>
      <aside className="auth-brand-area" aria-label="Placement readiness">
        <div className="auth-grid" aria-hidden="true" />
        <div className="auth-emblem" aria-hidden="true"><span /><span /><span /><img src="/skillion.svg" alt="" /></div>
        <div className="auth-brand-content">
          <p>Show the work behind your progress.</p>
          <span>Practise, review your evidence, then prepare for the next round.</span>
        </div>
      </aside>
      <main className="auth-body" id="main-content">{children}</main>
    </div>
  )
}

export function SessionStatus({ error, onRetry }: { error?: string; onRetry?: () => void }) {
  return (
    <AccountLayout>
      <div className="auth-content">
        {error ? (
          <>
            <h1 id="page-heading" tabIndex={-1}>Could not open Skillion</h1>
            <p className="form-notice notice-error" role="alert">{error}</p>
            <button className="primary-button" onClick={onRetry} type="button">Try again</button>
          </>
        ) : (
          <p className="loading-line" role="status">
            <LoaderCircle className="spinner" size={19} aria-hidden="true" /> Checking your session…
          </p>
        )}
      </div>
    </AccountLayout>
  )
}

export function AuthPage({ mode, registeredEmail, onRegistered, onSignedIn }: AuthPageProps) {
  const registering = mode === 'register'
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState(registeredEmail ?? '')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fields, setFields] = useState<Record<string, string>>({})

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setFields({})
    if (registering && password !== confirmation) {
      setFields({ confirm_password: 'The two passwords must match.' })
      return
    }

    setBusy(true)
    try {
      if (registering) {
        const user = await accountApi.register({ full_name: fullName, email, password })
        onRegistered(user.email)
      } else {
        onSignedIn(await accountApi.login({ email, password }))
      }
    } catch (requestError) {
      setError(errorMessage(requestError))
      if (requestError instanceof ApiError) setFields(requestError.fields)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AccountLayout>
      <div className="auth-content">
        <h1 id="page-heading" tabIndex={-1}>
          {registering ? 'Create a student account' : 'Sign in to Skillion'}
        </h1>
        <p className="auth-intro">
          {registering
            ? 'Set up your account to access the student workspace.'
            : 'Access your placement readiness workspace.'}
        </p>
        {!registering && registeredEmail && !error && (
          <p className="form-notice notice-success" role="status">Account created. Sign in to continue.</p>
        )}
        {error && <p className="form-notice notice-error" role="alert">{error}</p>}

        <form className="auth-form" onSubmit={submit} aria-busy={busy}>
          <fieldset className="form-fields" disabled={busy}>
            {registering && (
              <InputField
                name="full_name" label="Full name" autoComplete="name" required minLength={2} maxLength={100}
                value={fullName} onChange={(event) => setFullName(event.target.value)} error={fields.full_name}
              />
            )}
            <InputField
              name="email" label="Email address" type="email" autoComplete="username" required maxLength={254}
              value={email} onChange={(event) => setEmail(event.target.value)} error={fields.email}
            />
            <InputField
              name="password" label="Password" type="password" required maxLength={128} showPasswordControl
              autoComplete={registering ? 'new-password' : 'current-password'}
              minLength={registering ? 12 : undefined}
              hint={registering ? 'Use at least 12 characters.' : undefined}
              value={password} onChange={(event) => setPassword(event.target.value)} error={fields.password}
            />
            {registering && (
              <InputField
                name="confirm_password" label="Confirm password" type="password" autoComplete="new-password"
                required maxLength={128} showPasswordControl value={confirmation}
                onChange={(event) => setConfirmation(event.target.value)} error={fields.confirm_password}
              />
            )}
          </fieldset>

          <button className="primary-button auth-submit" disabled={busy} type="submit">
            {busy ? (
              <>
                <LoaderCircle className="spinner" size={18} aria-hidden="true" />
                {registering ? 'Creating account…' : 'Signing in…'}
              </>
            ) : (
              <>
                {registering ? 'Create account' : 'Sign in'} <ArrowRight size={17} aria-hidden="true" />
              </>
            )}
          </button>
        </form>

        <p className="auth-switch">
          {registering ? 'Already have an account? ' : 'New to Skillion? '}
          <a href={pageHref(registering ? loginPage.id : registerPage.id)}>
            {registering ? 'Sign in' : 'Create a student account'}
          </a>
        </p>
      </div>
    </AccountLayout>
  )
}
