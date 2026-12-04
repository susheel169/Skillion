import { BadgeCheck, GraduationCap, LoaderCircle, Save, SlidersHorizontal } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { accountApi } from '../../api/account'
import type { ProfileUpdate, StudentProfile, User } from '../../api/account'
import { ApiError, errorMessage } from '../../api/client'
import { InputField } from '../../components/forms/InputField'

interface ProfilePageProps {
  onSessionExpired: () => void
  onUserUpdated: (user: User) => void
}

function profileDraft(profile: StudentProfile) {
  return {
    full_name: profile.user.full_name,
    email: profile.user.email,
    roll_number: profile.roll_number ?? '',
    college: profile.college ?? '',
    department: profile.department ?? '',
    graduation_year: profile.graduation_year?.toString() ?? '',
    cgpa: profile.cgpa ?? '',
    preferred_languages: profile.preferred_languages.join('\n'),
    technical_skills: profile.technical_skills.join('\n'),
    target_job_roles: profile.target_job_roles.join('\n'),
    current_password: '',
  }
}

function splitEntries(value: string) {
  return value.split('\n').map((entry) => entry.trim()).filter(Boolean)
}

interface EntriesFieldProps {
  name: string
  label: string
  placeholder: string
  value: string
  onChange: (value: string) => void
  error?: string
}

function EntriesField({ name, label, placeholder, value, onChange, error }: EntriesFieldProps) {
  return (
    <div className="account-field">
      <label htmlFor={name}>{label}</label>
      <div className="account-input">
        <textarea
          id={name}
          name={name}
          rows={2}
          placeholder={placeholder}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${name}-error` : undefined}
        />
      </div>
      {error && <p className="field-error" id={`${name}-error`}>{error}</p>}
    </div>
  )
}

export function ProfilePage({ onSessionExpired, onUserUpdated }: ProfilePageProps) {
  const [profile, setProfile] = useState<StudentProfile | null>(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const request = new AbortController()
    accountApi.profile(request.signal).then(setProfile).catch((failure: unknown) => {
      if (request.signal.aborted) return
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired()
      else setError(errorMessage(failure))
    })
    return () => request.abort()
  }, [attempt, onSessionExpired])

  return (
    <>
      <div className="page-heading">
        <div>
          <h1 id="page-heading" tabIndex={-1}>Student Profile</h1>
          <p>Manage your academic details, skills, and placement interests.</p>
        </div>
      </div>
      {profile ? (
        <ProfileForm profile={profile} onSessionExpired={onSessionExpired} onUserUpdated={onUserUpdated} />
      ) : (
        <section className="panel profile-panel">
          {error ? (
            <>
              <p className="form-notice notice-error" role="alert">{error}</p>
              <button className="primary-button" type="button" onClick={() => {
                setError('')
                setAttempt((previous) => previous + 1)
              }}>Try again</button>
            </>
          ) : (
            <p className="loading-line" role="status">
              <LoaderCircle className="spinner" size={18} aria-hidden="true" /> Loading your profile…
            </p>
          )}
        </section>
      )}
    </>
  )
}

function ProfileForm({
  profile,
  onSessionExpired,
  onUserUpdated,
}: ProfilePageProps & { profile: StudentProfile }) {
  const [draft, setDraft] = useState(() => profileDraft(profile))
  const [savedEmail, setSavedEmail] = useState(profile.user.email)
  const [busy, setBusy] = useState(false)
  const [success, setSuccess] = useState(false)
  const [error, setError] = useState('')
  const [fields, setFields] = useState<Record<string, string>>({})
  const changingEmail = draft.email.trim().toLowerCase().normalize('NFC') !== savedEmail

  function edit(name: keyof typeof draft, value: string) {
    setSuccess(false)
    setDraft((previous) => ({ ...previous, [name]: value }))
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setSuccess(false)
    setError('')
    setFields({})

    const update: ProfileUpdate = {
      full_name: draft.full_name,
      email: draft.email,
      roll_number: draft.roll_number.trim() || null,
      college: draft.college.trim() || null,
      department: draft.department.trim() || null,
      graduation_year: draft.graduation_year === '' ? null : Number(draft.graduation_year),
      cgpa: draft.cgpa === '' ? null : draft.cgpa,
      preferred_languages: splitEntries(draft.preferred_languages),
      technical_skills: splitEntries(draft.technical_skills),
      target_job_roles: splitEntries(draft.target_job_roles),
    }
    if (changingEmail) update.current_password = draft.current_password

    try {
      const saved = await accountApi.saveProfile(update)
      setDraft(profileDraft(saved))
      setSavedEmail(saved.user.email)
      onUserUpdated(saved.user)
      setSuccess(true)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSessionExpired()
        return
      }
      setError(errorMessage(failure))
      if (failure instanceof ApiError) setFields(failure.fields)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="profile-form" onSubmit={save} aria-busy={busy}>
      <fieldset className="form-fields profile-columns" disabled={busy}>
        <section className="panel profile-panel" aria-labelledby="academic-heading">
          <header className="profile-section-heading">
            <span className="metric-icon violet"><GraduationCap size={21} aria-hidden="true" /></span>
            <div>
              <h2 id="academic-heading">Personal and academic details</h2>
              <p>Full name and email are required.</p>
            </div>
          </header>
          <div className="profile-field-grid">
            <div className="wide-field">
              <InputField
                name="full_name" label="Full name" autoComplete="name" required minLength={2} maxLength={100}
                value={draft.full_name} onChange={(event) => edit('full_name', event.target.value)}
                error={fields.full_name}
              />
            </div>
            <div className="wide-field">
              <InputField
                name="email" label="Email address" type="email" autoComplete="username" required maxLength={254}
                value={draft.email} onChange={(event) => edit('email', event.target.value)} error={fields.email}
              />
            </div>
            {changingEmail && (
              <div className="wide-field">
                <InputField
                  name="current_password" label="Current password" type="password" required maxLength={128}
                  autoComplete="current-password" showPasswordControl hint="Required to change your sign-in email."
                  value={draft.current_password} onChange={(event) => edit('current_password', event.target.value)}
                  error={fields.current_password}
                />
              </div>
            )}
            <div className="wide-field">
              <InputField
                name="roll_number" label="Roll number" maxLength={32}
                hint="Use letters, digits, dots, slashes, underscores, or hyphens."
                value={draft.roll_number} onChange={(event) => edit('roll_number', event.target.value)}
                error={fields.roll_number}
              />
            </div>
            <div className="wide-field">
              <InputField
                name="college" label="College" minLength={2} maxLength={120}
                value={draft.college} onChange={(event) => edit('college', event.target.value)} error={fields.college}
              />
            </div>
            <div className="wide-field">
              <InputField
                name="department" label="Department" minLength={2} maxLength={100}
                value={draft.department} onChange={(event) => edit('department', event.target.value)}
                error={fields.department}
              />
            </div>
            <InputField
              name="graduation_year" label="Graduation year" type="number" min={2000} max={2100} step={1}
              value={draft.graduation_year} onChange={(event) => edit('graduation_year', event.target.value)}
              error={fields.graduation_year}
            />
            <InputField
              name="cgpa" label="CGPA (out of 10)" type="number" min={0} max={10} step={0.01}
              value={draft.cgpa} onChange={(event) => edit('cgpa', event.target.value)} error={fields.cgpa}
            />
          </div>
        </section>

        <section className="panel profile-panel" aria-labelledby="preferences-heading">
          <header className="profile-section-heading">
            <span className="metric-icon violet"><SlidersHorizontal size={20} aria-hidden="true" /></span>
            <div>
              <h2 id="preferences-heading">Skills and preferences</h2>
              <p>Enter one item per line.</p>
            </div>
          </header>
          <div className="profile-field-grid profile-field-stack">
            <EntriesField
              name="preferred_languages" label="Preferred programming languages" placeholder={'Java\nPython'}
              value={draft.preferred_languages} onChange={(value) => edit('preferred_languages', value)}
              error={fields.preferred_languages}
            />
            <EntriesField
              name="technical_skills" label="Technical skills (self-reported)" placeholder={'SQL\nReact'}
              value={draft.technical_skills} onChange={(value) => edit('technical_skills', value)}
              error={fields.technical_skills}
            />
            <EntriesField
              name="target_job_roles" label="Target job roles" placeholder={'Backend Developer\nQA Engineer'}
              value={draft.target_job_roles} onChange={(value) => edit('target_job_roles', value)}
              error={fields.target_job_roles}
            />
          </div>
          <div className="verified-skills">
            <BadgeCheck size={20} aria-hidden="true" />
            <div>
              <h3>Assessment-verified skills</h3>
              <p>Assessment results track topic performance. Verified skill records are planned.</p>
            </div>
          </div>
        </section>
      </fieldset>

      <div className="profile-actions">
        <div>
          {error && <p className="form-notice notice-error" role="alert">{error}</p>}
          {success && <p className="form-notice notice-success" role="status">Profile saved.</p>}
        </div>
        <button className="primary-button" type="submit" disabled={busy}>
          {busy ? <LoaderCircle className="spinner" size={17} aria-hidden="true" /> : <Save size={17} aria-hidden="true" />}
          {busy ? 'Saving…' : 'Save profile'}
        </button>
      </div>
    </form>
  )
}
