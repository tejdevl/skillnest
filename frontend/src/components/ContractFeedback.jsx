import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { Star } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { api } from '../services/api'
import { displayDate, jobError } from '../utils/jobFields'
import { FormField } from './FormFields'
import { JobRequestStatus } from './JobDisplay'
import { ReportButton } from './ReportButton'

export function Rating({ value }) {
  return <span className="rating-line"><Star size={17} aria-hidden="true" /> {value} out of 5</span>
}

export function ReviewCard({ review, privateHistory = false }) {
  return (
    <article className="listing review-card">
      <div className="workspace-heading">
        <h3>{review.reviewer.name}{privateHistory && ' reviewed ' + review.recipient.name}</h3>
        <Rating value={review.rating} />
      </div>
      {review.is_moderated && <span className="job-badge">Hidden from public reviews</span>}
      <p className="job-prose">{review.feedback}</p>
      <div className="review-footer">
        <time dateTime={review.created_at}>Posted {displayDate(review.created_at)}</time>
        {!privateHistory && <ReportButton key={review.id} type="review" id={review.id} compact />}
      </div>
    </article>
  )
}

export function ContractFeedback({ contract }) {
  const { user } = useAuth()
  const path = 'reviews/contracts/' + contract.id + '/'
  const request = useApiRequest(path, user.id)
  const [pending, setPending] = useState(false)
  const submitting = useRef(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const other = contract.is_owner ? contract.freelancer.name : contract.owner.name

  async function submit(event) {
    event.preventDefault()
    if (submitting.current) return
    const fields = new FormData(event.currentTarget)
    const feedback = fields.get('feedback').trim()
    if (!feedback) {
      setError('Enter your feedback.')
      return
    }
    submitting.current = true
    setPending(true)
    setError('')
    try {
      await api.post(path, { rating: Number(fields.get('rating')), feedback })
      setNotice('Review submitted.')
      request.retry()
    } catch (error) {
      setError(jobError(error, 'We couldn’t submit your review.'))
      if (error.response?.status === 409) request.retry()
    } finally {
      submitting.current = false
      setPending(false)
    }
  }

  return (
    <section className="project-entries" aria-labelledby="contract-feedback">
      <h2 id="contract-feedback">Contract reviews</h2>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <JobRequestStatus request={request} subject="contract reviews" />
      {error && <p className="form-error" role="alert">{error}</p>}
      {request.data?.results.length === 0 && !request.data.can_review && <p>Reviews open when the contract is completed.</p>}
      {request.data?.can_review && (
        <form className="listing account-form" onSubmit={submit}>
          <h3>Review {other}</h3>
          <p>Your rating, feedback, and display name will appear in public reviews.</p>
          <FormField name="rating" label="Rating">
            <select id="rating" name="rating" required defaultValue="">
              <option value="" disabled>Choose a rating</option>
              {[5, 4, 3, 2, 1].map((value) => <option key={value} value={value}>{value} out of 5</option>)}
            </select>
          </FormField>
          <FormField name="feedback" label="Feedback">
            <textarea id="feedback" name="feedback" required rows={4} maxLength={2000} />
          </FormField>
          <button className="button primary" type="submit" disabled={pending}>{pending ? 'Submitting…' : 'Submit review'}</button>
        </form>
      )}
      {request.data?.results.map((review) => <ReviewCard key={review.id} review={review} privateHistory />)}
    </section>
  )
}

export function ReviewLink({ id, children }) {
  return <Link to={'/people/' + id + '/reviews'}>{children}</Link>
}
