import { useState } from 'react'
import { SkillMatch } from '../components/SkillMatch'
import { ArrowLeft } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { JobActionDialog } from '../components/JobActionDialog'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { MessageButton } from '../components/MessageButton'
import { ProjectField, StatusFilter } from '../components/ProjectDisplay'
import { useApiRequest } from '../hooks/useApiRequest'
import { reviewProposal, submitProposal } from '../services/projects'
import { getFormErrors } from '../utils/formErrors'
import { jobError } from '../utils/jobFields'
import { budgetText, durationInput, durationText, formatMoney, moneyInput, projectStatuses, proposalStatuses } from '../utils/projectFields'

function ProposalForm({ project }) {
  const navigate = useNavigate()
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    fields.description = fields.description.trim()
    if (!fields.description) {
      setErrors({ description: 'Describe your approach to the project.' })
      return
    }
    setErrors({})
    setSaving(true)
    try {
      await submitProposal(project.id, fields)
      navigate('/dashboard/proposals', { replace: true, state: { notice: 'Proposal submitted.' } })
    } catch (error) {
      setErrors(getFormErrors(error, jobError(error, error.response?.status === 404
        ? 'This project is no longer accepting proposals.' : 'We couldn’t submit your proposal. Check the fields and try again.')))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="account-panel company-form-panel">
      <h1>Submit a proposal</h1>
      <p>{project.title} · {budgetText(project)}</p>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <form onSubmit={submit}>
        <fieldset className="account-form company-form-fields" disabled={saving}>
          <div className="form-columns">
            <ProjectField name="bid_amount" label={`Bid amount (${project.currency})`} errors={errors} required {...moneyInput}
              min={project.budget_min} max={project.budget_max} />
            <ProjectField name="duration_days" label="Proposed duration in days" errors={errors} required {...durationInput}
              defaultValue={project.delivery_days} />
          </div>
          <ProjectField name="description" label="Proposal description" as="textarea" errors={errors} required maxLength={5000} rows={6} />
          <div className="form-actions">
            <button className="button primary" type="submit">{saving ? 'Submitting…' : 'Submit proposal'}</button>
          </div>
        </fieldset>
      </form>
    </div>
  )
}

export function ProposePage() {
  const { id } = useParams()
  const request = useApiRequest(`projects/${encodeURIComponent(id)}/`)
  const project = request.data
  return (
    <section className="shell interior account-workspace">
      <Link className="company-back" to={`/projects/${encodeURIComponent(id)}`}>
        <ArrowLeft size={16} aria-hidden="true" /> Back to project
      </Link>
      <JobRequestStatus request={request} subject="project" />
      {project?.is_owner && <p role="alert">You own this project. You can review proposals from My Freelance Projects.</p>}
      {project?.proposal_id && <p>You already submitted a proposal. <Link to="/dashboard/proposals">View my proposals</Link></p>}
      {project && !project.is_owner && !project.proposal_id && <ProposalForm key={id} project={project} />}
    </section>
  )
}

function ProposalCard({ proposal, ownerView = false, children }) {
  return (
    <article className="listing job-detail project-entry">
      <div className="workspace-heading">
        <h2>{ownerView ? proposal.applicant.name : proposal.project_title}</h2>
        <strong>{proposalStatuses[proposal.status]}</strong>
      </div>
      <p>{formatMoney(proposal.bid_amount, proposal.currency)} · {durationText(proposal.duration_days)}</p>
      <p className="job-prose">{proposal.description}</p>
      <SkillMatch match={proposal.skill_match} />
      <div className="job-actions">
        {children}
        {proposal.can_message && <MessageButton type="proposal" id={proposal.id} />}
        {proposal.contract_id &&
          <Link className="button primary" to={`/dashboard/contracts/${proposal.contract_id}`}>View contract</Link>}
      </div>
    </article>
  )
}

export function MyProposalsPage() {
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const request = useApiRequest(`projects/proposals/mine/?${params}`)
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading"><h1>My proposals</h1><Link to="/projects">Browse freelance projects</Link></div>
      {location.state?.notice && <p className="form-notice" role="status">{location.state.notice}</p>}
      {params.has('proposal') ? <button className="button secondary" type="button" onClick={() => setParams({})}>Show all proposals</button> :
      <div className="project-filter">
        <StatusFilter label="Proposal status" options={proposalStatuses} params={params} setParams={setParams} />
      </div>}
      <JobRequestStatus request={request} subject="your proposals" />
      {request.data && (
        <>
          {!request.data.count && <p>{params.has('status') ? 'No proposals match this status.' : 'You haven’t submitted a proposal yet.'}</p>}
          <div className="project-entries">
            {request.data.results.map((proposal) => <ProposalCard key={proposal.id} proposal={proposal} />)}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
    </section>
  )
}

const reviewActions = {
  SHORTLISTED: {
    title: 'Shortlist this proposal?', confirm: 'Shortlist',
    description: 'The freelancer will see that you shortlisted their proposal.', success: 'Proposal shortlisted.',
  },
  ACCEPTED: {
    title: 'Accept this freelancer?', confirm: 'Accept proposal',
    description: 'This creates a contract at the proposed amount and duration, closes the project to new proposals, and rejects other pending proposals.',
    success: 'Proposal accepted and contract created.',
  },
  REJECTED: {
    title: 'Reject this proposal?', confirm: 'Reject proposal', destructive: true,
    description: 'The freelancer will see that their proposal was rejected. This decision is final.', success: 'Proposal rejected.',
  },
}

export function ReviewProposalsPage() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const base = `projects/mine/${encodeURIComponent(id)}/`
  const projectRequest = useApiRequest(base)
  const project = projectRequest.data
  const request = useApiRequest(project ? `${base}proposals/?${params}` : null)
  const [action, setAction] = useState(null)
  const [notice, setNotice] = useState('')

  function updated(message) {
    setNotice(message)
    setAction(null)
    if (params.has('status') && params.has('page')) setParams({ status: params.get('status') })
    else request.retry()
    projectRequest.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard/projects"><ArrowLeft size={16} aria-hidden="true" /> My Freelance Projects</Link>
      <JobRequestStatus request={projectRequest} subject="project" />
      {notice && <p className="form-notice" role="status">{notice}</p>}
      {project && (
        <>
          <div className="workspace-heading">
            <div><h1>{project.deleted_at ? 'Proposal history' : 'Review proposals'}</h1>
              <p>{project.title} · {project.deleted_at ? 'Deleted' : projectStatuses[project.status]}</p></div>
            {project.contract_id && <Link className="button primary" to={`/dashboard/contracts/${project.contract_id}`}>View contract</Link>}
          </div>
          {params.has('proposal') ? <button className="button secondary" type="button" onClick={() => setParams({})}>Show all proposals</button> :
          <div className="project-filter">
            <StatusFilter label="Proposal status" options={proposalStatuses} params={params} setParams={setParams} />
          </div>}
          <JobRequestStatus request={request} subject="proposals" />
          {request.data && (
            <>
              {!request.data.count && <p>{params.has('status') ? 'No proposals match this status.' : 'There are no proposals for this project yet.'}</p>}
              <div className="project-entries">
                {request.data.results.map((proposal) => (
                  <ProposalCard key={proposal.id} proposal={proposal} ownerView>
                    {proposal.review_options.map((status) => (
                      <button className={`button ${status === 'ACCEPTED' ? 'primary' : 'secondary'}`} type="button" key={status}
                        onClick={() => setAction({
                          ...reviewActions[status],
                          request: () => reviewProposal(project.id, proposal.id, status),
                        })}>{reviewActions[status].confirm}</button>
                    ))}
                  </ProposalCard>
                ))}
              </div>
              <JobPagination data={request.data} params={params} setParams={setParams} />
            </>
          )}
        </>
      )}
      {action && <JobActionDialog action={action} onCancel={() => setAction(null)} onSuccess={updated} />}
    </section>
  )
}
