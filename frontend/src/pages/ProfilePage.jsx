import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { Pencil } from 'lucide-react'
import { FormField } from '../components/FormFields'
import { useAuth } from '../context/AuthContext'
import { fieldError, getFormErrors } from '../utils/formErrors'

const profileFields = [
  { name: 'headline', label: 'Headline', maxLength: 150 },
  { name: 'location', label: 'Location', maxLength: 120, autoComplete: 'address-level2' },
  { name: 'education', label: 'Education', maxLength: 250 },
  { name: 'bio', label: 'Bio', maxLength: 2000, multiline: true },
]

export function ProfilePage() {
  const { user } = useAuth()
  const location = useLocation()
  const name = [user.first_name, user.last_name].filter(Boolean).join(' ')
  const accountType = user.role === 'RECRUITER' ? 'Recruiter' : 'Member'

  return (
    <section className="shell interior account-workspace">
      <div className="workspace-heading">
        <h1>Your profile</h1>
        <Link className="button secondary" to="/profile/edit"><Pencil size={16} aria-hidden="true" />Edit profile</Link>
      </div>
      {location.state?.saved && <p className="form-notice" role="status">Profile saved.</p>}
      <div className="account-panel profile-panel">
        <h2>{name || 'Your account'}</h2>
        <p>{user.headline || accountType}</p>
        <dl className="profile-details">
          <div><dt>Email</dt><dd>{user.email}</dd></div>
          <div><dt>Account type</dt><dd>{accountType}</dd></div>
          {profileFields.filter(({ name }) => name !== 'headline').map(({ name, label }) => (
            <div key={name}><dt>{label}</dt><dd>{user[name] || '—'}</dd></div>
          ))}
        </dl>
      </div>
    </section>
  )
}

export function EditProfilePage() {
  const { user, updateProfile } = useAuth()
  const navigate = useNavigate()
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState({})

  async function submit(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setErrors({})
    setSubmitting(true)
    try {
      await updateProfile(values)
      navigate('/profile', { replace: true, state: { saved: true } })
    } catch (error) {
      const message = error.response?.status === 400
        ? 'Check the highlighted fields.'
        : 'We couldn’t save your profile. Please try again.'
      setErrors(getFormErrors(error, message))
    } finally {
      setSubmitting(false)
    }
  }

  function profileField({ name, label, multiline, ...props }) {
    const error = fieldError(errors, name)
    const Input = multiline ? 'textarea' : 'input'
    return (
      <FormField key={name} name={name} label={label} error={error}>
        <Input id={name} name={name} defaultValue={user[name]} aria-invalid={Boolean(error)}
          aria-describedby={error ? `${name}-error` : undefined} {...props} />
      </FormField>
    )
  }

  return (
    <section className="shell interior">
      <div className="account-panel">
        <h1>Edit profile</h1>
        {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
        <form className="account-form" onSubmit={submit}>
          <div className="form-columns">
            {profileField({ name: 'first_name', label: 'First name', maxLength: 150, autoComplete: 'given-name' })}
            {profileField({ name: 'last_name', label: 'Last name', maxLength: 150, autoComplete: 'family-name' })}
          </div>
          {profileFields.map(profileField)}
          <div className="form-actions">
            <button className="button primary" type="submit" disabled={submitting}>
              {submitting ? 'Saving…' : 'Save profile'}
            </button>
            <Link className="button secondary" to="/profile">Cancel</Link>
          </div>
        </form>
      </div>
    </section>
  )
}
