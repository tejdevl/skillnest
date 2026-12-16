import { ArrowLeft, ArrowRight, Briefcase, CalendarDays, MapPin, Monitor } from 'lucide-react'
import { Link } from 'react-router'
import { useApiRequest } from '../hooks/useApiRequest'
import { displayDate, employmentTypes, jobError, salaryText, workModes } from '../utils/jobFields'
import { CompanyLogo, VerificationBadge } from './CompanyDisplay'
import { ListingCard, ListingField } from './ListingCard'
import { EmptyState, ErrorState, LoadingState } from './PageStatus'

export function JobRequestStatus({ request, subject = 'jobs' }) {
  if (request.loading) return <LoadingState subject={subject} />
  if (!request.error) return null
  const missing = request.error.response?.status === 404
  return (
    <ErrorState retry={missing ? undefined : request.retry}>
        {missing ? ({ job: 'This job is unavailable.', project: 'This project is unavailable.',
          contract: 'This contract is unavailable.' }[subject] || 'These results are unavailable.')
          : jobError(request.error, `We couldn’t load ${subject}.`)}
    </ErrorState>
  )
}

export function JobSkills({ skills, limit = skills.length }) {
  const remaining = skills.length - limit
  return skills.length > 0 && (
    <ul className="tags" aria-label="Required skills">
      {skills.slice(0, limit).map((skill) => <li key={skill}>{skill}</li>)}
      {remaining > 0 && (
        <li className="listing-tile-more">
          <span aria-hidden="true">+{remaining}</span><span className="sr-only">{remaining} more skills</span>
        </li>
      )}
    </ul>
  )
}

export function ListingSkills({ skills, match }) {
  if (!match && !skills.length) return null
  return (
    <div className="listing-tile-skills">
      {match && <span className="job-badge">{match.match_percentage === null ? 'Unscored' : `${match.match_percentage}% match`}</span>}
      <JobSkills skills={skills} limit={2} />
    </div>
  )
}

export function JobCard({ job, to = `/jobs/${job.id}`, heading, detailLabel, status, children }) {
  return (
    <ListingCard className="job-card" title={job.title} to={to} icon={<CompanyLogo logo={job.company.logo} />}
      subtitle={job.company.name} heading={heading} detailLabel={detailLabel} status={status} actions={children}>
      {job.salary_min != null && <strong className="listing-tile-budget">{salaryText(job)}</strong>}
      <div className="listing-tile-meta">
        <ListingField icon={MapPin} label="Location">{job.location}</ListingField>
        <ListingField icon={Monitor} label="Work mode">{workModes[job.work_mode]}</ListingField>
        <ListingField icon={CalendarDays} label="Apply by" visibleLabel>
          <time dateTime={job.deadline}>{displayDate(job.deadline)}</time>
        </ListingField>
        <ListingField icon={Briefcase} label="Employment type">{employmentTypes[job.employment_type]}</ListingField>
      </div>
      <ListingSkills skills={job.required_skills} match={job.skill_match} />
    </ListingCard>
  )
}

export function JobCompanyLink({ company }) {
  return (
    <div className="job-company-link">
      <CompanyLogo logo={company.logo} />
      <Link to={`/companies/${company.slug}`}>{company.name}</Link>
      <VerificationBadge verified={company.is_verified} />
    </div>
  )
}

export function PublishedJobs({ company, sharedRequest }) {
  const query = company ? new URLSearchParams({ company }) : ''
  const companyJobs = useApiRequest(sharedRequest ? null : `jobs/?${query}`)
  const request = sharedRequest || companyJobs
  return (
    <section className="opportunity-section" aria-labelledby="published-jobs">
      <div className="section-heading">
        <h2 id="published-jobs">{company ? 'Open jobs' : 'Latest jobs'}</h2>
        <Link to={company ? `/jobs?${query}` : '/jobs'}>View jobs <ArrowRight size={16} aria-hidden="true" /></Link>
      </div>
      <JobRequestStatus request={request} />
      {request.data && (request.data.count ? (
        <div className="listing-grid">
          {request.data.results.slice(0, 4).map((job) => <JobCard key={job.id} job={job} />)}
        </div>
      ) : <EmptyState icon={Briefcase} title={company ? 'This company has no open jobs' : 'No open jobs yet'} />)}
    </section>
  )
}

export function JobPagination({ data, params, setParams }) {
  const page = Number(params.get('page') || 1)
  function change(value) {
    const next = new URLSearchParams(params)
    if (value === 1) next.delete('page')
    else next.set('page', value)
    setParams(next)
  }
  if (!data.previous && !data.next) return null
  return (
    <nav className="company-pagination" aria-label="Result pages">
      <button className="button secondary" type="button" disabled={!data.previous}
        onClick={() => change(page - 1)}><ArrowLeft size={16} aria-hidden="true" /> Previous</button>
      <span>Page {page}</span>
      <button className="button secondary" type="button" disabled={!data.next}
        onClick={() => change(page + 1)}>Next <ArrowRight size={16} aria-hidden="true" /></button>
    </nav>
  )
}
