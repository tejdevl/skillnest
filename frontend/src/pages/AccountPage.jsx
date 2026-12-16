import { useState } from 'react'
import { ArrowLeft, BriefcaseBusiness, Building2 } from 'lucide-react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { FormField, PasswordField } from '../components/FormFields'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'
import { fieldError, getFormErrors } from '../utils/formErrors'

export function AccountPage({ register = false }) {
  const { user, loading, login } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [submitting, setSubmitting] = useState(false)
  const [errors, setErrors] = useState({})
  const from = location.state?.from
  const title = register ? 'Create your account' : 'Log in'

  if (loading) return <section className="shell interior"><p role="status">Checking your session…</p></section>
  if (user) return <Navigate to={user.is_superuser && user.is_staff ? '/admin' : from || '/dashboard'} replace />

  async function submit(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (register) {
      values.first_name = values.first_name.trim()
      values.last_name = values.last_name.trim()
      if (!values.first_name) {
        setErrors({ first_name: 'Enter your first name.', form: 'Check the highlighted field.' })
        return
      }
      if (values.password !== values.password_confirm) {
        setErrors({ password_confirm: 'The passwords do not match.', form: 'Check the highlighted field.' })
        return
      }
    }

    setErrors({})
    setSubmitting(true)
    try {
      if (register) {
        await api.post('auth/register/', values)
        navigate('/login', { replace: true, state: { email: values.email, registered: true, from } })
      } else {
        await login(values)
      }
    } catch (error) {
      const message = error.response?.status === 401 && !register
        ? 'The email or password is incorrect.'
        : 'We couldn’t complete your request. Please try again.'
      setErrors(getFormErrors(error, error.response?.status === 400 ? 'Check the highlighted fields.' : message))
    } finally {
      setSubmitting(false)
    }
  }

  function textField(name, label, props) {
    const error = fieldError(errors, name)
    return (
      <FormField name={name} label={label} error={error}>
        <input
          name={name} id={name} aria-invalid={Boolean(error)}
          aria-describedby={error ? `${name}-error` : undefined} {...props}
        />
      </FormField>
    )
  }


  return (
    <section className="shell interior auth-layout">
      <div className="account-panel">
        <Link className="company-back" to="/"><ArrowLeft size={16} aria-hidden="true" /> Back to SkillNest</Link>
        <h1>{title}</h1>
        <p>{register ? 'Join SkillNest as a member or recruiter.' : 'Access your SkillNest dashboard and profile.'}</p>
        {!register && location.state?.registered && <p className="form-notice" role="status">Your account is ready. Log in to continue.</p>}
        {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
        <form className="account-form" onSubmit={submit}>
          {register && (
            <div className="form-columns">
              {textField('first_name', 'First name', { autoComplete: 'given-name', maxLength: 150, required: true })}
              {textField('last_name', 'Last name (optional)', { autoComplete: 'family-name', maxLength: 150 })}
            </div>
          )}
          {textField('email', 'Email address', {
            type: 'email', autoComplete: 'username', maxLength: 254, required: true, defaultValue: location.state?.email,
          })}
          <PasswordField
            name="password" label="Password" error={fieldError(errors, 'password')}
            autoComplete={register ? 'new-password' : 'current-password'}
            minLength={register ? 8 : undefined} maxLength={register ? 128 : undefined}
          />
          {register && (
            <>
              <PasswordField
                name="password_confirm" label="Confirm password" error={fieldError(errors, 'password_confirm')}
                autoComplete="new-password" maxLength={128}
              />
              <FormField name="role" label="Account type" error={fieldError(errors, 'role')}>
                <select id="role" name="role" defaultValue="MEMBER" aria-invalid={Boolean(errors.role)}
                  aria-describedby={errors.role ? 'role-error' : undefined}>
                  <option value="MEMBER">Member</option>
                  <option value="RECRUITER">Recruiter</option>
                </select>
              </FormField>
            </>
          )}
          <button className="button primary" type="submit" disabled={submitting}>
            {submitting ? (register ? 'Creating account…' : 'Logging in…') : title}
          </button>
        </form>
        <p className="account-switch">
          {register ? 'Already have an account? ' : 'New to SkillNest? '}
          <Link to={register ? '/login' : '/register'} state={{ from }}>{register ? 'Log in' : 'Sign up'}</Link>
        </p>
      </div>
      <aside className="auth-overview" aria-label="Ways to use SkillNest">
        <div className="auth-art" aria-hidden="true" />
        <div className="auth-use-cases">
          <div><BriefcaseBusiness size={21} aria-hidden="true" /><div><strong>For members</strong><p>Apply for jobs or bid on freelance projects.</p></div></div>
          <div><Building2 size={21} aria-hidden="true" /><div><strong>For recruiters</strong><p>Post jobs and manage candidates across your companies.</p></div></div>
        </div>
      </aside>
    </section>
  )
}
