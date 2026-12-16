import { ArrowLeft, ArrowRight } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { JobCard, JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { EmptyState } from '../components/PageStatus'
import { ProjectCard } from '../components/ProjectDisplay'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'

function RecommendationResults({ kind, page, preview = false, params, setParams }) {
  const { user } = useAuth()
  const request = useApiRequest(`${kind}/recommended/?${new URLSearchParams({ page })}`, user.id)
  const listings = kind === 'jobs' ? 'jobs' : 'freelance projects'
  return (
    <>
      <JobRequestStatus request={request} subject={`recommended ${listings}`} />
      {request.data && (
        request.data.count ? (
          <>
            <div className="listing-grid">
              {(preview ? request.data.results.slice(0, 3) : request.data.results).map((listing) => (
                kind === 'jobs' ? <JobCard key={listing.id} job={listing} /> : <ProjectCard key={listing.id} project={listing} />
              ))}
            </div>
            {!preview && <JobPagination data={request.data} params={params} setParams={setParams} />}
          </>
        ) : <EmptyState title={`No eligible ${listings} to recommend right now`} />
      )}
    </>
  )
}

function ProfilePrompt() {
  const { user } = useAuth()
  return !user.skills?.length && (
    <p><Link to="/profile/edit">Add skills to your profile</Link> to get personalized matches.</p>
  )
}

export function DashboardRecommendations() {
  return (
    <section className="dashboard-marketplace" aria-labelledby="dashboard-recommendations">
      <h2 id="dashboard-recommendations">Recommended for you</h2>
      <ProfilePrompt />
      {['jobs', 'projects'].map((kind) => (
        <section key={kind} className="recommendation-preview" aria-labelledby={`dashboard-recommended-${kind}`}>
          <div className="section-heading">
            <h3 id={`dashboard-recommended-${kind}`}>{kind === 'jobs' ? 'Jobs' : 'Freelance projects'}</h3>
            <Link to={`/dashboard/recommended-${kind}`}>
              View recommended {kind === 'jobs' ? 'jobs' : 'freelance projects'} <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
          <RecommendationResults kind={kind} page={1} preview />
        </section>
      ))}
    </section>
  )
}

export function RecommendationsPage({ kind }) {
  const [params, setParams] = useSearchParams()
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <h1 className="listing-section-title">{kind === 'jobs' ? 'Recommended jobs' : 'Recommended Freelance Projects'}</h1>
      <ProfilePrompt />
      <RecommendationResults kind={kind} page={params.get('page') || 1} params={params} setParams={setParams} />
    </section>
  )
}
