import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { ArrowUpRight, MapPin, Pencil } from 'lucide-react'
import { AvatarEditor } from '../components/AvatarEditor'
import { FormField } from '../components/FormFields'
import { ReviewLink } from '../components/ContractFeedback'
import { ProfileSkillsEditor } from '../components/ProfileSkillsEditor'
import { SkillChips } from '../components/SkillMatch'
import { UserAvatar } from '../components/UserAvatar'
import { useAuth } from '../context/AuthContext'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { workModes } from '../utils/jobFields'

const profileLinks = [
  { name: 'github_url', label: 'GitHub' },
  { name: 'linkedin_url', label: 'LinkedIn' },
  { name: 'portfolio_url', label: 'Portfolio' },
]

const availability = { AVAILABLE: 'Available', LIMITED: 'Limited availability', UNAVAILABLE: 'Unavailable' }

function ProfileSection({ title, children }) {
  return <section className="portfolio-panel"><h2>{title}</h2>{children}</section>
}

export function ProfilePage() {
  const { user } = useAuth()
  const location = useLocation()
  const name = [user.first_name, user.last_name].filter(Boolean).join(' ')
  const member = user.role === 'MEMBER'
  const accountType = member ? 'Member' : 'Recruiter'
  const profileChecks = [name, user.headline, user.location, user.bio, user.education, user.avatar_version,
    user.availability, profileLinks.some(({ name }) => user[name])]
  if (member) profileChecks.push(user.skills?.length, user.experience_years != null, user.preferred_location || user.preferred_work_mode)
  const completeness = Math.round(profileChecks.filter(Boolean).length * 100 / profileChecks.length)
  const links = profileLinks.filter(({ name }) => /^https?:\/\//i.test(user[name] ?? ''))

  return (
    <section className="shell interior account-workspace">
      <div className="workspace-heading">
        <h1>Your profile</h1>
        <Link className="button secondary" to="/profile/edit"><Pencil size={16} aria-hidden="true" />Edit profile</Link>
      </div>
      {location.state?.saved && <p className="form-notice" role="status">Profile saved.</p>}
      <div className="portfolio-intro">
        <div className="portfolio-cover" aria-hidden="true" />
        <div className="portfolio-identity">
          <UserAvatar id={user.id} name={name} version={user.avatar_version} className="portfolio-avatar" />
          <div className="portfolio-title">
            <div>
              <h2>{name || 'Your account'}</h2>
              <p>{user.headline || accountType}</p>
              {user.location && <p className="portfolio-location"><MapPin size={16} aria-hidden="true" />{user.location}</p>}
            </div>
            <div className="portfolio-badges">
              <span className="company-badge">{accountType}</span>
              {user.availability && <span className="company-badge">{availability[user.availability]}</span>}
            </div>
          </div>
        </div>
      </div>
      <div className="portfolio-grid">
        <div className="portfolio-column">
          <ProfileSection title="About">
            <p className="portfolio-text">{user.bio || 'Add a short introduction to your profile.'}</p>
          </ProfileSection>
          {member && (
            <ProfileSection title="Skills">
              {user.skills?.length ? <SkillChips skills={user.skills} label="Your skills" /> : <p>No skills added yet.</p>}
            </ProfileSection>
          )}
          <ProfileSection title="Education">
            <p className="portfolio-text">{user.education || 'No education added yet.'}</p>
          </ProfileSection>
          {member && (
            <ProfileSection title="Career preferences">
              <dl className="profile-details">
                <div><dt>Experience</dt><dd>{user.experience_years != null ? `${user.experience_years} years` : '—'}</dd></div>
                <div><dt>Preferred location</dt><dd>{user.preferred_location || '—'}</dd></div>
                <div><dt>Preferred work mode</dt><dd>{workModes[user.preferred_work_mode] || '—'}</dd></div>
              </dl>
            </ProfileSection>
          )}
        </div>
        <div className="portfolio-column">
          <ProfileSection title="Profile completeness">
            <div className="portfolio-progress">
              <progress aria-label="Profile completeness" value={completeness} max="100" />
              <strong>{completeness}%</strong>
            </div>
            {!user.availability && <p>Set your availability in Edit profile.</p>}
          </ProfileSection>
          <ProfileSection title="Professional links">
            {links.length ? (
              <ul className="portfolio-links">
                {links.map(({ name, label }) => (
                  <li key={name}><a href={user[name]}>{label}<ArrowUpRight size={15} aria-hidden="true" /></a></li>
                ))}
              </ul>
            ) : <p>No professional links added yet.</p>}
          </ProfileSection>
          <ProfileSection title="Account">
            <dl className="profile-details"><div><dt>Email</dt><dd>{user.email}</dd></div></dl>
            <div className="job-actions">
              <ReviewLink id={user.id}>Your public reviews</ReviewLink>
              <Link to="/reports">Your reports</Link>
            </div>
          </ProfileSection>
        </div>
      </div>
    </section>
  )
}

export function EditProfilePage() {
  const { user, updateProfile } = useAuth()
  const navigate = useNavigate()
  const [submitting, setSubmitting] = useState(false)
  const [creatingSkill, setCreatingSkill] = useState(false)
  const [skills, setSkills] = useState(user.skills ?? [])
  const [errors, setErrors] = useState({})
  const member = user.role === 'MEMBER'

  async function submit(event) {
    event.preventDefault()
    if (creatingSkill || submitting) return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    if (member) {
      values.experience_years = values.experience_years === '' ? null : Number(values.experience_years)
      values.skill_ids = skills.map(({ id }) => id)
    }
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
        <Input id={name} name={name} defaultValue={user[name] ?? ''} aria-invalid={Boolean(error)}
          aria-describedby={error ? `${name}-error` : undefined} {...props} />
      </FormField>
    )
  }

  function selectField(name, label, placeholder, choices) {
    const error = fieldError(errors, name)
    return (
      <FormField name={name} label={label} error={error}>
        <select id={name} name={name} defaultValue={user[name] ?? ''} aria-invalid={Boolean(error)}
          aria-describedby={error ? `${name}-error` : undefined}>
          <option value="">{placeholder}</option>
          {Object.entries(choices).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
        </select>
      </FormField>
    )
  }

  return (
    <section className="shell interior portfolio-edit">
      <div className="workspace-heading"><h1>Edit profile</h1></div>
      <AvatarEditor name={`${user.first_name} ${user.last_name}`} />
      <form className="account-form" onSubmit={submit}>
        {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
        <div className="portfolio-panel portfolio-fields">
          <h2>About you</h2>
          <div className="form-columns">
            {profileField({ name: 'first_name', label: 'First name', maxLength: 150, autoComplete: 'given-name' })}
            {profileField({ name: 'last_name', label: 'Last name', maxLength: 150, autoComplete: 'family-name' })}
          </div>
          {profileField({ name: 'headline', label: 'Headline', maxLength: 150 })}
          <div className="form-columns">
            {profileField({ name: 'location', label: 'Location', maxLength: 120, autoComplete: 'address-level2' })}
            {selectField('availability', 'Availability', 'Not specified', availability)}
          </div>
          {profileField({ name: 'bio', label: 'Bio', maxLength: 2000, multiline: true, rows: 4 })}
          {profileField({ name: 'education', label: 'Education', maxLength: 250 })}
        </div>
        {member && (
          <div className="portfolio-panel portfolio-fields">
            <h2>Career preferences and skills</h2>
            <div className="form-columns">
              {profileField({ name: 'experience_years', label: 'Years of experience', type: 'number', min: 0, max: 80, step: 1 })}
              {profileField({ name: 'preferred_location', label: 'Preferred location', maxLength: 150 })}
            </div>
            {selectField('preferred_work_mode', 'Preferred work mode', 'No preference', workModes)}
            <ProfileSkillsEditor skills={skills} setSkills={setSkills} busy={submitting}
              creating={creatingSkill} setCreating={setCreatingSkill} error={fieldError(errors, 'skill_ids')} />
          </div>
        )}
        <div className="portfolio-panel portfolio-fields">
          <h2>Professional links</h2>
          {profileLinks.map(({ name, label }) => profileField({ name, label, type: 'url', maxLength: 254 }))}
        </div>
        <div className="form-actions">
          <button className="button primary" type="submit" disabled={submitting || creatingSkill}>
            {submitting ? 'Saving…' : 'Save profile'}
          </button>
          <Link className="button secondary" to="/profile">Cancel</Link>
        </div>
      </form>
    </section>
  )
}
