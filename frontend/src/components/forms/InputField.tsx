import { Eye, EyeOff } from 'lucide-react'
import { useState } from 'react'
import type { ComponentPropsWithoutRef } from 'react'

interface InputFieldProps extends Omit<ComponentPropsWithoutRef<'input'>, 'id' | 'name'> {
  name: string
  label: string
  hint?: string
  error?: string
  showPasswordControl?: boolean
}

export function InputField({
  name, label, hint, error, showPasswordControl, type = 'text', ...props
}: InputFieldProps) {
  const [visible, setVisible] = useState(false)
  const describedBy = [
    hint ? `${name}-hint` : '',
    error ? `${name}-error` : '',
  ].filter(Boolean).join(' ')

  return (
    <div className="account-field">
      <label htmlFor={name}>{label}</label>
      <div className={`account-input${showPasswordControl ? ' password-input' : ''}`}>
        <input
          {...props}
          id={name}
          name={name}
          type={showPasswordControl && visible ? 'text' : type}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy || undefined}
        />
        {showPasswordControl && (
          <button
            className="password-toggle"
            onClick={() => setVisible((previous) => !previous)}
            type="button"
            aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
          >
            {visible ? <EyeOff size={17} aria-hidden="true" /> : <Eye size={17} aria-hidden="true" />}
          </button>
        )}
      </div>
      {hint && <p className="field-hint" id={`${name}-hint`}>{hint}</p>}
      {error && <p className="field-error" id={`${name}-error`}>{error}</p>}
    </div>
  )
}
