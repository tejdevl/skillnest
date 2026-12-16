import { ArrowRight, Briefcase, Building2, Code2, FolderOpen, PanelsTopLeft, Terminal } from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { CompanyCard, CompanyRequestStatus } from '../components/CompanyDisplay'
import { PublishedJobs } from '../components/JobDisplay'
import { MarketplaceSearch } from '../components/MarketplaceSearch'
import { EmptyState } from '../components/PageStatus'
import { OpenProjects } from '../components/ProjectDisplay'
import { useApiRequest } from '../hooks/useApiRequest'
import { useCompanyRequest } from '../hooks/useCompanyRequest'

const discoveryLinks = [
  { to: '/jobs?skill=React', icon: Code2, label: 'Frontend jobs' },
  { to: '/projects?skill=Figma', icon: PanelsTopLeft, label: 'Design projects' },
  { to: '/jobs?skill=Python', icon: Terminal, label: 'Python jobs' },
]

function OpportunityPreview({ jobs, projects }) {
  const job = jobs.data?.results[0]
  const project = projects.data?.results[0]
  const loading = jobs.loading || projects.loading
  return (
    <aside className="hero-preview" aria-labelledby="hero-preview-title">
      <div className="hero-preview-content">
        <h2 id="hero-preview-title">Latest opportunities</h2>
        {job && <Link to={`/jobs/${job.id}`} className="hero-preview-link">
          <span className="skill-icon"><Briefcase size={18} aria-hidden="true" /></span>
          <span><small>Job · {job.company.name}</small><strong>{job.title}</strong></span>
          <ArrowRight size={16} aria-hidden="true" />
        </Link>}
        {project && <Link to={`/projects/${project.id}`} className="hero-preview-link">
          <span className="skill-icon"><FolderOpen size={18} aria-hidden="true" /></span>
          <span><small>Freelance · Posted by {project.owner.name}</small><strong>{project.title}</strong></span>
          <ArrowRight size={16} aria-hidden="true" />
        </Link>}
        {!job && !project && (loading
          ? <p role="status">Loading opportunities…</p>
          : <p>{jobs.error || projects.error ? 'Opportunities are temporarily unavailable.' : 'No open listings right now. Check back soon.'}</p>)}
      </div>
    </aside>
  )
}

export function HomePage() {
  const navigate = useNavigate()
  const companies = useCompanyRequest('')
  const jobs = useApiRequest('jobs/?')
  const projects = useApiRequest('projects/')
  const announcements = useApiRequest('announcements/')

  return (
    <>
      <div className="shell home-intro">
        <section className="hero">
          <div className="hero-inner">
            <p className="eyebrow">Jobs and freelance work</p>
            <h1>Find work that fits <em>your skills.</em></h1>
            <p className="hero-description">Find your next role, take on a freelance project, or get to know the teams hiring.</p>
            <div className="hero-actions">
              <MarketplaceSearch label="Search jobs" placeholder="Job title or keyword" action="Find jobs"
                onSubmit={(search) => navigate(search ? `/jobs?${new URLSearchParams({ search })}` : '/jobs')} />
              <Link className="inline-action" to="/projects">Explore freelance projects <ArrowRight size={16} aria-hidden="true" /></Link>
            </div>
          </div>
          <OpportunityPreview jobs={jobs} projects={projects} />
        </section>
        <div className="discovery-links">
          <h2>Explore by skill</h2>
          {discoveryLinks.map(({ to, icon: Icon, label }) => (
            <Link key={to} to={to}><Icon size={16} aria-hidden="true" />{label}</Link>
          ))}
        </div>
      </div>
      {announcements.data?.length > 0 && <section className="shell platform-notices" aria-label="Platform announcements">
        {announcements.data.map((item) => <article className="listing" key={item.id}><h2>{item.title}</h2><p>{item.body}</p></article>)}
      </section>}
      <div className="shell home-listings">
        <PublishedJobs sharedRequest={jobs} />
        <OpenProjects request={projects} />
        <section className="opportunity-section" aria-labelledby="home-companies">
          <div className="section-heading">
            <h2 id="home-companies">Explore companies</h2>
            <Link to="/companies">View companies <ArrowRight size={16} aria-hidden="true" /></Link>
          </div>
          <CompanyRequestStatus request={companies} />
          {companies.data && (companies.data.count ? (
            <div className="listing-grid">
              {companies.data.results.slice(0, 4).map((company) => <CompanyCard key={company.slug} company={company} heading="h3" />)}
            </div>
          ) : <EmptyState icon={Building2} title="No companies yet" />)}
        </section>
      </div>
    </>
  )
}
