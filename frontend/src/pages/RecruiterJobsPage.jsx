import { useState } from 'react'
import { ArrowLeft, Plus } from 'lucide-react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { ActionMenu } from '../components/ActionMenu'
import { DashboardCounts } from '../components/DashboardCounts'
import { JobActionDialog } from '../components/JobActionDialog'
import { JobCard, JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { EmptyState } from '../components/PageStatus'
import { useApiRequest } from '../hooks/useApiRequest'
import { changeJobStatus, restoreJob } from '../services/jobs'
import { jobActions, jobStatuses } from '../utils/jobFields'

const descriptions = {
  PUBLISHED: 'Publishing makes this job visible to members and opens applications through its deadline.',
  CLOSED: 'Closing hides this job and stops new applications. You can still review its applicants.',
  ARCHIVED: 'Archiving makes this job and its application history read-only in recruiter management.',
}
const countLabels = [['total', 'All jobs'], ['open', 'Open jobs'], ['draft', 'Drafts'], ['archived', 'Archived jobs'], ['applications', 'Applications']]

export function RecruiterJobsPage() {
  const [params, setParams] = useSearchParams()
  const { state } = useLocation()
  const request = useApiRequest(`jobs/mine/?${params}`)
  const [confirmation, setConfirmation] = useState(null)
  const [notice, setNotice] = useState(state?.notice || '')
  const status = params.get('status')
  const company = params.get('company')
  const counts = useApiRequest(company ? `jobs/mine/counts/?${new URLSearchParams({ company })}` : 'jobs/mine/counts/')

  function filter(value) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (value) next.set('status', value)
    else next.delete('status')
    setParams(next)
  }

  function ask(job, nextStatus) {
    const action = jobActions[nextStatus]
    setConfirmation({
      title: `${action} job`,
      description: `${job.title}. ${descriptions[nextStatus]}`,
      confirm: action,
      success: `Job ${jobStatuses[nextStatus].toLowerCase()}.`,
      destructive: nextStatus === 'ARCHIVED',
      request: () => changeJobStatus(job.id, nextStatus),
    })
  }

  function askRestore(job) {
    setConfirmation({
      title: 'Unarchive job',
      description: `${job.title}. This returns the job to Draft or Closed and keeps its application history. You can publish it separately.`,
      confirm: 'Unarchive job',
      success: (restored) => `Job unarchived as ${jobStatuses[restored.status].toLowerCase()}.`,
      request: () => restoreJob(job.id),
    })
  }

  function complete(message, job) {
    setNotice(typeof message === 'function' ? message(job) : message)
    setConfirmation(null)
    if (status && request.data?.results.length === 1 && request.data.previous) {
      const next = new URLSearchParams(params)
      const page = Number(params.get('page')) - 1
      if (page === 1) next.delete('page')
      else next.set('page', page)
      setParams(next, { replace: true })
    }
    request.retry()
    counts.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading">
        <h1 className="listing-section-title">Manage jobs</h1>
        <Link className="button primary" to={company ? `new?company=${encodeURIComponent(company)}` : 'new'}>
          <Plus size={18} aria-hidden="true" /> Post a job
        </Link>
      </div>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      {company && <Link to="/dashboard/jobs">Show jobs from all your companies</Link>}
      {counts.data && <DashboardCounts data={counts.data} labels={countLabels} />}
      {counts.error && <JobRequestStatus request={counts} subject="job counts" />}
      <nav className="company-tabs" aria-label="Job status">
        {[['', 'All statuses'], ...Object.entries(jobStatuses)].map(([value, label]) => (
          <button type="button" key={value} aria-pressed={(status || '') === value} onClick={() => filter(value)}>{label}</button>
        ))}
      </nav>
      <JobRequestStatus request={request} subject="your jobs" />
      {request.data && (
        <>
          {!request.data.count && <EmptyState title={status ? 'No jobs with this status' : 'No jobs in this view'} />}
          <div className="listing-grid job-management-grid">
            {request.data.results.map((job) => (
              <JobCard key={job.id} job={job} to={`${job.id}/applicants`}
                detailLabel={`Applicants (${job.application_count})`} status={<p className="job-status-line">
                  <strong className="job-badge">{jobStatuses[job.status]}</strong>
                  {!job.company_active && <span>Company archived</span>}
                  {(job.is_moderated || job.company_moderated) && <span>Hidden by moderation</span>}
                </p>}>
                {job.company_active && job.status !== 'ARCHIVED' &&
                  <Link className="button secondary" to={`${job.id}/edit`}>Edit</Link>}
                {job.can_restore &&
                  <button className="button secondary" type="button" onClick={() => askRestore(job)}>Unarchive job</button>}
                {job.status_options.length > 0 && (
                  <ActionMenu label={job.title}>
                    {job.status_options.map((value) => (
                      <button type="button" key={value} onClick={() => ask(job, value)}>{jobActions[value]}</button>
                    ))}
                  </ActionMenu>
                )}
              </JobCard>
            ))}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
      {confirmation && <JobActionDialog action={confirmation} onCancel={() => setConfirmation(null)} onSuccess={complete} />}
    </section>
  )
}
