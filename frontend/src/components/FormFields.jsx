import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'

export function FormField({ name, label, error, children }) {
  return (
    <div className="form-field">
      <label htmlFor={name}>{label}</label>
      {children}
      {error && <span className="field-error" id={`${name}-error`}>{error}</span>}
    </div>
  )
}

export function PasswordField({ name, label, error, ...props }) {
  const [visible, setVisible] = useState(false)
  const Icon = visible ? EyeOff : Eye

  return (
    <FormField name={name} label={label} error={error}>
      <div className="password-field">
        <input
          id={name} name={name} type={visible ? 'text' : 'password'} required
          aria-invalid={Boolean(error)} aria-describedby={error ? `${name}-error` : undefined}
          {...props}
        />
        <button
          type="button" aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
          onClick={() => setVisible(!visible)}
        >
          <Icon size={18} aria-hidden="true" />
        </button>
      </div>
    </FormField>
  )
}
