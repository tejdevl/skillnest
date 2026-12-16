import { useState } from 'react'
import { SkillMatch } from '../components/SkillMatch'
import { ArrowLeft } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { FormField } from '../components/FormFields'
import { JobActionDialog } from '../components/JobActionDialog'
import { JobCompanyLink, JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { ResumeAccess } from '../components/ResumeAccess'
import { MessageButton } from '../components/MessageButton'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { reviewApplication, submitApplication, withdrawApplication } from '../services/jobs'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { applicationStatuses, displayDate, jobError, MAX_RESUME_BYTES, reviewActions } from '../utils/jobFields'

function ApplicationForm({ job }) {
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const resumeError = fieldError(errors, 'resume')
  const coverError = fieldError(errors, 'cover_letter')

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const resume = fields.get('resume')
    if (!resume?.name.toLowerCase().endsWith('.pdf') || resume.size === 0 || resume.size > MAX_RESUME_BYTES) {
      setErrors({ resume: 'Choose a PDF file up to 5 MB.' })
      return
    }
    fields.set('job', job.id)
    setErrors({})
    setBusy(true)
    try {
      await submitApplication(fields)
      navigate('/dashboard/applications', { replace: true, state: { notice: 'Application submitted.' } })
    } catch (error) {
      setErrors(getFormErrors(error, jobError(error, error.response?.status === 400
        ? 'Check the highlighted fields.' : 'We couldn’t submit your application. Try again.')))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="account-panel company-form-panel">
      <h1>Apply for {job.title}</h1>
      <JobCompanyLink company={job.company} />
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <form onSubmit={submit} aria-busy={busy}>
        <fieldset className="account-form company-form-fields" disabled={busy}>
          <FormField name="resume" label="Resume (PDF)" error={resumeError}>
            <input id="resume" name="resume" type="file" accept=".pdf,application/pdf" required
              aria-invalid={Boolean(resumeError)} aria-describedby={resumeError ? 'resume-help resume-error' : 'resume-help'} />
            <small id="resume-help">Upload an unlocked PDF up to 5 MB. The recruiter who owns this job can view it.</small>
          </FormField>
          <FormField name="cover_letter" label="Cover letter (optional)" error={coverError}>
            <textarea id="cover_letter" name="cover_letter" maxLength={5000} rows={6}
              aria-invalid={Boolean(coverError)} aria-describedby={coverError ? 'cover_letter-error' : undefined} />
          </FormField>
          <div className="form-actions">
            <button className="button primary" type="submit">{busy ? 'Submitting…' : 'Submit application'}</button>
            <Link className="button secondary" to={`/jobs/${job.id}`}>Cancel</Link>
          </div>
        </fieldset>
      </form>
    </div>
  )
}

export function ApplyPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const request = useApiRequest(`jobs/${encodeURIComponent(id)}/`, user.id)
  return (
    <section className="shell interior account-workspace">
      <Link className="company-back" to={`/jobs/${id}`}><ArrowLeft size={16} aria-hidden="true" /> Job details</Link>
      <JobRequestStatus request={request} subject="job" />
      {request.data?.application_id
        ? <p>You already applied to this job. <Link to="/dashboard/applications">View your applications</Link>.</p>
        : request.data && <ApplicationForm key={id} job={request.data} />}
    </section>
  )
}

function applicationRequest(path, jobId) {
  return jobId ? `applications/recruiter/${encodeURIComponent(jobId)}/?${path}` : `applications/mine/?${path}`
}

function ApplicationsList({ jobId, initialNotice }) {
  const [params, setParams] = useSearchParams()
  const [confirmation, setConfirmation] = useState(null)
  const [notice, setNotice] = useState(initialNotice)
  const request = useApiRequest(applicationRequest(params, jobId))
  const status = params.get('status')

  function filter(value) {
    setParams(value ? { status: value } : {})
  }

  function ask(application, nextStatus) {
    const withdraw = nextStatus === 'WITHDRAWN'
    const action = withdraw ? 'Withdraw' : reviewActions[nextStatus]
    setConfirmation({
      title: withdraw ? 'Withdraw application' : `${action} applicant`,
      description: withdraw
        ? `Withdraw your application for ${application.job.title}? You cannot apply to this job again.`
        : `${action} ${application.name || application.email}? The candidate will see the updated status.`,
      confirm: action,
      destructive: withdraw || nextStatus === 'REJECTED',
      request: withdraw ? () => withdrawApplication(application.id) : () => reviewApplication(jobId, application.id, nextStatus),
      success: `Application ${applicationStatuses[nextStatus].toLowerCase()}.`,
    })
  }

  function complete(message) {
    setNotice(message)
    setConfirmation(null)
    if (status && request.data.results.length === 1 && request.data.previous) {
      const next = new URLSearchParams(params)
      const page = Number(params.get('page')) - 1
      if (page === 1) next.delete('page')
      else next.set('page', page)
      setParams(next, { replace: true })
    }
    request.retry()
  }

  return (
    <>
      {notice && <p role="status" className="form-notice">{notice}</p>}
      {params.has('application') ? <button className="button secondary" type="button" onClick={() => setParams({})}>Show all applications</button> :
      <div className="job-status-filter">
        <label htmlFor="application-status">Application status</label>
        <select id="application-status" value={status || ''} onChange={(event) => filter(event.target.value)}>
          <option value="">All statuses</option>
          {Object.entries(applicationStatuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>}
      <JobRequestStatus request={request} subject="applications" />
      {request.data && (
        <>
          {!request.data.count && <p>No applications match this view.</p>}
          <div className="application-list">
            {request.data.results.map((application) => (
              <article className="listing application-card" key={application.id}>
                <header>
                  {jobId ? (
                    <div><h2>{application.name || application.email}</h2>{application.name && <p>{application.email}</p>}</div>
                  ) : (
                    <div>
                      <h2>{application.job.is_public ? <Link to={`/jobs/${application.job.id}`}>{application.job.title}</Link>
                        : application.job.title}</h2>
                      <p>{application.job.company.name}</p>
                    </div>
                  )}
                  <span className="job-badge">{applicationStatuses[application.status]}</span>
                </header>
                <p className="job-deadline">Applied {displayDate(application.created_at)}</p>
                <SkillMatch match={application.skill_match} />
                {application.cover_letter && (
                  <details>
                    <summary>Cover letter</summary>
                    <p className="job-prose">{application.cover_letter}</p>
                  </details>
                )}
                <div className="job-actions">
                  <ResumeAccess id={application.id} />
                  {application.can_message && <MessageButton type="application" id={application.id} />}
                  {jobId ? application.status_options.map((value) => (
                    <button key={value} className="button secondary" type="button"
                      onClick={() => ask(application, value)}>{reviewActions[value]}</button>
                  )) : application.can_withdraw && (
                    <button className="button danger-outline" type="button"
                      onClick={() => ask(application, 'WITHDRAWN')}>Withdraw</button>
                  )}
                </div>
              </article>
            ))}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
      {confirmation && <JobActionDialog action={confirmation} onCancel={() => setConfirmation(null)} onSuccess={complete} />}
    </>
  )
}

export function MyApplicationsPage() {
  const { state } = useLocation()
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading"><h1>My applications</h1><Link className="button secondary" to="/jobs">Browse jobs</Link></div>
      <ApplicationsList initialNotice={state?.notice || ''} />
    </section>
  )
}

export function ApplicantsPage() {
  const { id } = useParams()
  const request = useApiRequest(`jobs/mine/${encodeURIComponent(id)}/`)
  const job = request.data
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard/jobs"><ArrowLeft size={16} aria-hidden="true" /> Manage jobs</Link>
      <JobRequestStatus request={request} subject="job" />
      {job && (
        <>
          <div className="workspace-heading"><h1>Applicants for {job.title}</h1><p>{job.company.name}</p></div>
          {(!job.company_active || job.status === 'ARCHIVED') && <p>Archived job and company records are read-only.</p>}
          <ApplicationsList key={id} jobId={id} />
        </>
      )}
    </section>
  )
}
