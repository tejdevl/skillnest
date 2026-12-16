import { useState } from 'react'
import { SkillMatch } from '../components/SkillMatch'
import { ReportButton } from '../components/ReportButton'
import { ArrowLeft, Bookmark } from 'lucide-react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router'
import { MarketplaceDirectory } from '../components/MarketplaceDirectory'
import { EmptyState } from '../components/PageStatus'
import { JobCard, JobCompanyLink, JobPagination, JobRequestStatus, JobSkills } from '../components/JobDisplay'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { changeSavedJob } from '../services/jobs'
import { displayDate, employmentTypes, jobError, salaryText, workModes } from '../utils/jobFields'

const filterFields = [
  { name: 'location', label: 'Location', maxLength: 150 },
  { name: 'skill', label: 'Skill', maxLength: 60 },
  { name: 'work_mode', label: 'Work mode', choices: workModes },
  { name: 'employment_type', label: 'Employment type', choices: employmentTypes },
  { name: 'experience', label: 'Your years of experience', type: 'number', min: 0, max: 32767 },
]

export function JobsPage() {
  const [params, setParams] = useSearchParams()
  const request = useApiRequest(`jobs/?${params}`)
  const company = params.get('company')
  const data = request.data

  return (
    <MarketplaceDirectory title="Find jobs" description="Explore roles by skill, location and the way you want to work."
      action={company && <Link className="button secondary" to={`/companies/${encodeURIComponent(company)}`}>Back to company profile</Link>}
      searchLabel="Search jobs" placeholder="Job title or keyword"
      fields={filterFields} params={params} setParams={setParams}
      status={<JobRequestStatus request={request} subject="job results" />}
      count={data?.count} resultLabel={(count) => count === 1 ? '1 job' : `${count} jobs`}
      empty="No open jobs match your search"
      pagination={data && <JobPagination data={data} params={params} setParams={setParams} />}>
      {data?.results.map((job) => <JobCard key={job.id} job={job} />)}
    </MarketplaceDirectory>
  )
}

function SaveJobButton({ job, onChange }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function update() {
    setBusy(true)
    setError('')
    try {
      await changeSavedJob(job.id, job.is_saved)
      onChange(job.is_saved ? 'Job removed from your saved list.' : 'Job saved.')
    } catch (requestError) {
      setError(jobError(requestError, 'We couldn’t update your saved jobs. Try again.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button className="button secondary" type="button" onClick={update} disabled={busy} aria-pressed={job.is_saved}>
        <Bookmark size={17} aria-hidden="true" />{busy ? 'Updating…' : job.is_saved ? 'Remove saved job' : 'Save job'}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
    </>
  )
}

export function JobDetailPage() {
  const { id } = useParams()
  const { user, loading } = useAuth()
  const location = useLocation()
  const request = useApiRequest(`jobs/${encodeURIComponent(id)}/`, user?.id)
  const job = request.data
  const [notice, setNotice] = useState('')
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/jobs"><ArrowLeft size={16} aria-hidden="true" /> Jobs</Link>
      <JobRequestStatus request={request} subject="job" />
      {notice && <p role="status" className="form-notice">{notice}</p>}
      {job && (
        <article className="listing job-detail">
          <h1>{job.title}</h1>
          <JobCompanyLink company={job.company} />
          <dl className="profile-details job-details-list">
            <div><dt>Location</dt><dd>{job.location} · {workModes[job.work_mode]}</dd></div>
            <div><dt>Employment</dt><dd>{employmentTypes[job.employment_type]}</dd></div>
            <div><dt>Experience</dt><dd>{job.experience ? `${job.experience}+ years` : 'No minimum'}</dd></div>
            <div><dt>Salary</dt><dd>{salaryText(job)}</dd></div>
            <div><dt>Vacancies</dt><dd>{job.vacancies}</dd></div>
            <div><dt>Apply by</dt><dd>{displayDate(job.deadline)} (UTC)</dd></div>
          </dl>
          <section><h2>About the role</h2><p className="job-prose">{job.description}</p></section>
          <section><h2>Requirements</h2><p className="job-prose">{job.requirements}</p><JobSkills skills={job.required_skills} /></section>
          <SkillMatch match={job.skill_match} title="Your skill compatibility" />
          <div className="job-actions">
            {user?.role === 'MEMBER' && (
              <>
                {job.application_id
                  ? <Link className="button primary" to="/dashboard/applications">View your applications</Link>
                  : <Link className="button primary" to={`/jobs/${job.id}/apply`}>Apply for this job</Link>}
                <SaveJobButton job={job} onChange={(message) => { setNotice(message); request.retry() }} />
              </>
            )}
            {!user && !loading && (
              <Link className="button primary" to="/login" state={{ from: location }}>Log in to apply</Link>
            )}
            <ReportButton key={job.id} type="job" id={job.id} />
          </div>
        </article>
      )}
    </section>
  )
}

export function SavedJobsPage() {
  const [params, setParams] = useSearchParams()
  const request = useApiRequest(`jobs/saved/?${params}`)
  const [notice, setNotice] = useState('')

  function removed(message) {
    setNotice(message)
    if (request.data.results.length === 1 && request.data.previous) {
      const next = new URLSearchParams(params)
      const previous = Number(params.get('page')) - 1
      if (previous === 1) next.delete('page')
      else next.set('page', previous)
      setParams(next, { replace: true })
    }
    request.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading"><h1 className="listing-section-title">Saved jobs</h1><Link className="button secondary" to="/jobs">Browse jobs</Link></div>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <JobRequestStatus request={request} subject="saved jobs" />
      {request.data && (
        <>
          {!request.data.count && <EmptyState icon={Bookmark} title="No saved jobs currently open">Save a job from its details page to find it here.</EmptyState>}
          <div className="listing-grid">
            {request.data.results.map((job) => (
              <JobCard key={job.id} job={job}><SaveJobButton job={{ ...job, is_saved: true }} onChange={removed} /></JobCard>
            ))}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
    </section>
  )
}
