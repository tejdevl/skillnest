import { useState } from 'react'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router'
import { JobActionDialog } from '../components/JobActionDialog'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { MessageButton } from '../components/MessageButton'
import { ContractFeedback, ReviewLink } from '../components/ContractFeedback'
import { ProjectField, StatusFilter } from '../components/ProjectDisplay'
import { useApiRequest } from '../hooks/useApiRequest'
import { reviewWork, submitWork } from '../services/projects'
import { getFormErrors } from '../utils/formErrors'
import { displayDate, jobError } from '../utils/jobFields'
import { contractStatuses, durationText, formatMoney, submissionStatuses } from '../utils/projectFields'

export function ContractsPage() {
  const [params, setParams] = useSearchParams()
  const request = useApiRequest(`projects/contracts/?${params}`)
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading"><h1>My contracts</h1></div>
      <div className="project-filter">
        <StatusFilter label="Contract status" options={contractStatuses} params={params} setParams={setParams} />
      </div>
      <JobRequestStatus request={request} subject="contracts" />
      {request.data && (
        <>
          {!request.data.count && <p>{params.has('status') ? 'No contracts match this status.' : 'You don’t have a project contract yet.'}</p>}
          <div className="listing-grid">
            {request.data.results.map((contract) => (
              <article className="listing job-card" key={contract.id}>
                <h3><Link className="job-title-link" to={`/dashboard/contracts/${contract.id}`}>{contract.project_title}</Link></h3>
                <p>{contract.is_owner ? `Freelancer: ${contract.freelancer.name}` : `Client: ${contract.owner.name}`}</p>
                <p><strong>{contractStatuses[contract.status]}</strong> · {formatMoney(contract.bid_amount, contract.currency)}</p>
              </article>
            ))}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
    </section>
  )
}

function WorkForm({ contract, revising, onSuccess }) {
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const notes = fields.get('notes').trim()
    const delivery_links = fields.get('delivery_links').split(/\r?\n/).map((link) => link.trim()).filter(Boolean)
    const validation = {}
    if (!notes) validation.notes = 'Describe what you delivered.'
    if (!delivery_links.length || delivery_links.length > 5 || delivery_links.some((link) => link.length > 2048)) {
      validation.delivery_links = 'Enter one to five links of 2,048 characters or fewer each.'
    } else if (delivery_links.some((link) => !/^https?:\/\//i.test(link))) {
      validation.delivery_links = 'Use HTTP or HTTPS links.'
    }
    if (Object.keys(validation).length) {
      setErrors(validation)
      return
    }
    setErrors({})
    setBusy(true)
    try {
      await submitWork(contract.id, { notes, delivery_links })
      onSuccess(revising ? 'Revised work submitted.' : 'Work submitted for review.')
    } catch (error) {
      const messages = getFormErrors(error, jobError(error, 'We couldn’t submit the work. Check the fields and try again.'))
      if (messages.delivery_links && !Array.isArray(messages.delivery_links) && typeof messages.delivery_links === 'object') {
        messages.delivery_links = Object.entries(messages.delivery_links).map(([index, detail]) =>
          `Link ${Number(index) + 1} — ${detail.join(' ')}`)
      }
      setErrors(messages)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="listing job-detail project-entry" onSubmit={submit}>
      <h2>{revising ? 'Resubmit work' : 'Submit work'}</h2>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <fieldset className="account-form company-form-fields" disabled={busy}>
        <ProjectField name="notes" label="Delivery notes" as="textarea" errors={errors} rows={4} maxLength={5000} required />
        <ProjectField name="delivery_links" label="Delivery links (one per line)" as="textarea" errors={errors}
          rows={3} maxLength={10244} required placeholder="https://…" />
        <div className="form-actions">
          <button type="submit" className="button primary">{busy ? 'Submitting…' : revising ? 'Resubmit work' : 'Submit work'}</button>
        </div>
      </fieldset>
    </form>
  )
}

function RevisionForm({ contract, submission, onCancel, onSuccess }) {
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const revision_notes = new FormData(event.currentTarget).get('revision_notes').trim()
    if (!revision_notes) {
      setErrors({ revision_notes: 'Describe the revisions you need.' })
      return
    }
    setErrors({})
    setBusy(true)
    try {
      await reviewWork(contract.id, submission.id, { status: 'REVISION_REQUESTED', revision_notes })
      onSuccess('Revision requested.')
    } catch (error) {
      setErrors(getFormErrors(error, jobError(error, 'We couldn’t request a revision.')))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit}>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <fieldset className="account-form company-form-fields" disabled={busy}>
        <ProjectField name="revision_notes" label="Revision notes" as="textarea" errors={errors} rows={4} maxLength={5000} required />
        <div className="form-actions">
          <button type="submit" className="button primary">{busy ? 'Sending…' : 'Send revision request'}</button>
          <button type="button" className="button secondary" onClick={onCancel}>Cancel</button>
        </div>
      </fieldset>
    </form>
  )
}

function SubmissionCard({ contract, submission, onSuccess }) {
  const [revising, setRevising] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const canReview = contract.is_owner && contract.status === 'ACTIVE' && submission.status === 'SUBMITTED'

  return (
    <article className="listing job-detail project-entry">
      <div className="workspace-heading">
        <h3>{submissionStatuses[submission.status]}</h3>
        <time dateTime={submission.created_at}>Submitted {displayDate(submission.created_at)}</time>
      </div>
      <p className="job-prose">{submission.notes}</p>
      <ul className="project-delivery-links" aria-label="Delivery links">
        {submission.delivery_links.map((link, index) => (
          <li key={index}><a href={link} target="_blank" rel="noopener noreferrer">{link} <ExternalLink size={14} aria-label="Opens in new tab" /></a></li>
        ))}
      </ul>
      {submission.revision_notes && (
        <div><h4>Revision notes</h4><p className="job-prose">{submission.revision_notes}</p></div>
      )}
      {canReview && (revising ? (
        <RevisionForm contract={contract} submission={submission} onCancel={() => setRevising(false)} onSuccess={onSuccess} />
      ) : (
        <div className="job-actions">
          <button className="button secondary" type="button" onClick={() => setRevising(true)}>Request revision</button>
          <button className="button primary" type="button" onClick={() => setConfirm(true)}>Approve completion</button>
        </div>
      ))}
      {confirm && (
        <JobActionDialog action={{
          title: 'Approve this delivery?',
          description: 'This completes the contract and project and closes further work submissions.',
          confirm: 'Approve and complete',
          request: () => reviewWork(contract.id, submission.id, { status: 'APPROVED' }),
          success: 'Delivery approved. Contract and project completed.',
        }} onCancel={() => setConfirm(false)} onSuccess={onSuccess} />
      )}
    </article>
  )
}

export function ContractDetailPage() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const [notice, setNotice] = useState('')
  const endpoint = `projects/contracts/${encodeURIComponent(id)}/`
  const contractRequest = useApiRequest(endpoint)
  const contract = contractRequest.data
  const history = useApiRequest(contract ? `${endpoint}submissions/?${params}` : null)
  const firstPage = Number(params.get('page') || 1) === 1
  const latest = firstPage && history.data?.results[0]
  const canSubmit = firstPage && history.data && contract?.status === 'ACTIVE' && !contract.is_owner &&
    latest?.status !== 'SUBMITTED'

  function updated(message) {
    setNotice(message)
    if (!firstPage) setParams({})
    history.retry()
    contractRequest.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard/contracts"><ArrowLeft size={16} aria-hidden="true" /> My contracts</Link>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <JobRequestStatus request={contractRequest} subject="contract" />
      {contract && (
        <>
          <article className="listing job-detail">
            <div className="workspace-heading"><h1>{contract.project_title}</h1><strong>{contractStatuses[contract.status]}</strong></div>
            <dl className="profile-details job-details-list">
              <div><dt>Client</dt><dd><ReviewLink id={contract.participants.owner_id}>{contract.owner.name}</ReviewLink></dd></div>
              <div><dt>Freelancer</dt><dd><ReviewLink id={contract.participants.freelancer_id}>{contract.freelancer.name}</ReviewLink></dd></div>
              <div><dt>Agreed bid</dt><dd>{formatMoney(contract.bid_amount, contract.currency)}</dd></div>
              <div><dt>Agreed duration</dt><dd>{durationText(contract.duration_days)}</dd></div>
            </dl>
            <MessageButton type="contract" id={contract.id} />
          </article>
          {canSubmit && <WorkForm contract={contract} revising={latest?.status === 'REVISION_REQUESTED'} onSuccess={updated} />}
          <section className="project-entries" aria-labelledby="submission-history">
            <h2 id="submission-history">Submission history</h2>
            <JobRequestStatus request={history} subject="submission history" />
            {history.data && (
              <>
                {!history.data.count && <p>The freelancer hasn’t submitted work yet.</p>}
                {history.data.results.map((submission) => (
                  <SubmissionCard key={submission.id} contract={contract} submission={submission} onSuccess={updated} />
                ))}
                <JobPagination data={history.data} params={params} setParams={setParams} />
              </>
            )}
          </section>
          <ContractFeedback key={contract.id} contract={contract} />
        </>
      )}
    </section>
  )
}
