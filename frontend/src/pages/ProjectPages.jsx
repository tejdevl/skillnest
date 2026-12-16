import { useState } from 'react'
import { SkillMatch } from '../components/SkillMatch'
import { ReportButton } from '../components/ReportButton'
import { ArrowLeft, Bookmark } from 'lucide-react'
import { Link, useParams, useSearchParams } from 'react-router'
import { MarketplaceDirectory } from '../components/MarketplaceDirectory'
import { EmptyState } from '../components/PageStatus'
import { JobPagination, JobRequestStatus, JobSkills } from '../components/JobDisplay'
import { ProjectCard } from '../components/ProjectDisplay'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { changeSavedProject } from '../services/projects'
import { displayDate, jobError } from '../utils/jobFields'
import { currencyChoices } from '../utils/money'
import { budgetText, durationText, moneyInput, projectCategory } from '../utils/projectFields'

const filters = [
  { name: 'category', label: 'Category', maxLength: 80 },
  { name: 'skill', label: 'Skill', maxLength: 60 },
]

function prepareBudget(params, defaultCurrency) {
  const minimum = params.get('min_budget')
  const maximum = params.get('max_budget')
  if (minimum && maximum && Number(maximum) < Number(minimum)) return 'Maximum budget must be at least the minimum.'
  if ((minimum || maximum) && !params.has('currency') && defaultCurrency) params.set('currency', defaultCurrency)
}

export function ProjectsPage() {
  const [query, setParams] = useSearchParams()
  const params = new URLSearchParams(query)
  if (params.has('currency')) params.set('currency', params.get('currency').toUpperCase())
  const request = useApiRequest(`projects/?${params}`)
  const currencies = useApiRequest('projects/currencies/')
  const data = request.data
  const currencyData = currencies.data
  const fields = [...filters, {
    name: 'currency', label: 'Currency', emptyLabel: 'Any currency', disabled: !currencyData,
    choices: currencyChoices(currencyData?.codes || []),
    help: currencyData && `Budget filters default to ${currencyData.default}.`,
  },
  { name: 'min_budget', label: 'Minimum budget', disabled: !currencyData, ...moneyInput },
  { name: 'max_budget', label: 'Maximum budget', disabled: !currencyData, ...moneyInput }]

  return (
    <MarketplaceDirectory title="Freelance projects" description="Find an open brief that fits your skills and schedule."
      action={<Link className="button secondary" to="/dashboard/projects/new">Post a project</Link>}
      searchLabel="Search freelance projects" placeholder="Title or keyword"
      fields={fields} params={params} setParams={setParams} prepareFilters={(next) => prepareBudget(next, currencyData?.default)}
      status={<>
        {currencies.error && <JobRequestStatus request={currencies} subject="currency options" />}
        <JobRequestStatus request={request} subject="project results" />
      </>}
      count={data?.count} resultLabel={(count) => count === 1 ? '1 project' : `${count} projects`}
      empty="No open projects match your search"
      pagination={data && <JobPagination data={data} params={params} setParams={setParams} />}>
      {data?.results.map((project) => <ProjectCard key={project.id} project={project} />)}
    </MarketplaceDirectory>
  )
}

function SaveProjectButton({ project, onChange }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function toggle() {
    setBusy(true)
    setError('')
    try {
      await changeSavedProject(project.id, project.is_saved)
      onChange(project.is_saved ? 'Project removed from your saved list.' : 'Project saved.')
    } catch (requestError) {
      setError(jobError(requestError, 'We couldn’t update your saved freelance projects.'))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <button className="button secondary" type="button" onClick={toggle} disabled={busy}
        aria-pressed={Boolean(project.is_saved)}>
        <Bookmark size={17} aria-hidden="true" />{busy ? 'Updating…' : project.is_saved ? 'Remove saved project' : 'Save project'}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
    </>
  )
}

export function ProjectDetailPage() {
  const { id } = useParams()
  const { user, loading } = useAuth()
  const request = useApiRequest(`projects/${encodeURIComponent(id)}/`, user?.id)
  const [notice, setNotice] = useState('')
  const project = request.data
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/projects"><ArrowLeft size={16} aria-hidden="true" /> Freelance Projects</Link>
      <JobRequestStatus request={request} subject="project" />
      {notice && <p className="form-notice" role="status">{notice}</p>}
      {project && (
        <article className="listing job-detail">
          <h1>{project.title}</h1>
          <p>{projectCategory(project.category)} · Posted by {project.owner.name}</p>
          <dl className="profile-details job-details-list">
            <div><dt>Budget</dt><dd>{budgetText(project)}</dd></div>
            <div><dt>Delivery</dt><dd>{durationText(project.delivery_days)}</dd></div>
            <div><dt>Proposals due</dt><dd>{displayDate(project.proposal_deadline)} (UTC)</dd></div>
          </dl>
          <section><h2>Project description</h2><p className="job-prose">{project.description}</p></section>
          <JobSkills skills={project.required_skills} />
          <SkillMatch match={project.skill_match} title="Your skill compatibility" />
          {!loading && (
            <div className="job-actions">
              {project.is_owner && <Link className="button primary" to={`/dashboard/projects/${id}/proposals`}>Review proposals</Link>}
              {!project.is_owner && user?.role === 'MEMBER' && (project.proposal_id
                ? <Link className="button primary" to="/dashboard/proposals">View my proposals</Link>
                : <Link className="button primary" to={`/projects/${id}/propose`}>Submit a proposal</Link>)}
              {!user && <Link className="button primary" to="/login" state={{ from: { pathname: `/projects/${id}` } }}>
                Log in to save or apply
              </Link>}
              {user && <SaveProjectButton project={project} onChange={(message) => { setNotice(message); request.retry() }} />}
              <ReportButton key={project.id} type="project" id={project.id} />
            </div>
          )}
        </article>
      )}
    </section>
  )
}

export function SavedProjectsPage() {
  const [params, setParams] = useSearchParams()
  const [notice, setNotice] = useState('')
  const request = useApiRequest(`projects/saved/?${params}`)
  function removed(message) {
    setNotice(message)
    if (request.data.results.length === 1 && request.data.previous) {
      const next = new URLSearchParams(params)
      next.set('page', Number(params.get('page')) - 1)
      setParams(next)
    } else request.retry()
  }
  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading"><h1 className="listing-section-title">Saved Freelance Projects</h1><Link to="/projects">Browse freelance projects</Link></div>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <JobRequestStatus request={request} subject="saved freelance projects" />
      {request.data && (
        <>
          {!request.data.count && <EmptyState icon={Bookmark} title="No saved projects currently open">Save a project from its details page to find it here.</EmptyState>}
          <div className="listing-grid">
            {request.data.results.map((project) => (
              <ProjectCard key={project.id} project={project}>
                <SaveProjectButton project={{ ...project, is_saved: true }} onChange={removed} />
              </ProjectCard>
            ))}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
    </section>
  )
}
