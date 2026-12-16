import { useParams, useSearchParams } from 'react-router'
import { Rating, ReviewCard } from '../components/ContractFeedback'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { displayDate } from '../utils/jobFields'

export function PublicReviewsPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const request = useApiRequest('reviews/users/' + encodeURIComponent(id) + '/?' + params, user?.id)
  const data = request.data
  return (
    <section className="shell interior company-workspace">
      <h1>{data ? 'Reviews for ' + data.recipient.name : 'Public reviews'}</h1>
      <JobRequestStatus request={request} subject="public reviews" />
      {data && (
        <>
          <p className="review-summary">
            {data.average_rating != null && <Rating value={data.average_rating} />}
            <span>{data.count} {data.count === 1 ? 'review' : 'reviews'}</span>
          </p>
          {data.count === 0 && <p>This account has no public reviews yet.</p>}
          <div className="project-entries">
            {data.results.map((review) => <ReviewCard key={review.id} review={review} />)}
          </div>
          <JobPagination data={data} params={params} setParams={setParams} />
        </>
      )}
    </section>
  )
}

export function MyReportsPage() {
  const [params, setParams] = useSearchParams()
  const request = useApiRequest('reports/?' + params)
  return (
    <section className="shell interior company-workspace">
      <h1>Your reports</h1>
      <JobRequestStatus request={request} subject="your reports" />
      {request.data?.count === 0 && <p>You haven’t submitted any reports.</p>}
      <div className="project-entries">
        {request.data?.results.map((report) => (
          <article className="listing review-card" key={report.id}>
            <div className="workspace-heading">
              <h2>Report #{report.id}</h2><span className="job-badge">{report.status.toLowerCase()}</span>
            </div>
            <p className="report-target">{report.target_type} · Reported {displayDate(report.created_at)}</p>
            <p className="job-prose">{report.reason}</p>
          </article>
        ))}
      </div>
      {request.data && <JobPagination data={request.data} params={params} setParams={setParams} />}
    </section>
  )
}
