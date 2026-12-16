import { ArrowRight, CalendarDays, Clock3, FolderOpen } from 'lucide-react'
import { Link } from 'react-router'
import { displayDate } from '../utils/jobFields'
import { budgetText, durationText, projectCategory } from '../utils/projectFields'
import { fieldError } from '../utils/formErrors'
import { FormField } from './FormFields'
import { JobRequestStatus, ListingSkills } from './JobDisplay'
import { ListingCard, ListingField } from './ListingCard'
import { EmptyState } from './PageStatus'

export function ProjectCard({ project, to = `/projects/${project.id}`, detailLabel, status, children }) {
  return (
    <ListingCard className="job-card" title={project.title} to={to}
      icon={<span className="skill-icon"><FolderOpen size={18} aria-hidden="true" /></span>}
      subtitle={`${projectCategory(project.category)} · Posted by ${project.owner.name}`} detailLabel={detailLabel} status={status} actions={children}>
      <strong className="listing-tile-budget">{budgetText(project)}</strong>
      <div className="listing-tile-meta">
        <ListingField icon={CalendarDays} label="Proposals due" visibleLabel>
          <time dateTime={project.proposal_deadline}>{displayDate(project.proposal_deadline)}</time>
        </ListingField>
        <ListingField icon={Clock3} label="Delivery duration">{durationText(project.delivery_days)}</ListingField>
      </div>
      <ListingSkills skills={project.required_skills} match={project.skill_match} />
    </ListingCard>
  )
}

export function OpenProjects({ request }) {
  return (
    <section className="opportunity-section" aria-labelledby="open-projects">
      <div className="section-heading">
        <h2 id="open-projects">Open freelance projects</h2>
        <Link to="/projects">View freelance projects <ArrowRight size={16} aria-hidden="true" /></Link>
      </div>
      <JobRequestStatus request={request} subject="projects" />
      {request.data && (request.data.count ? (
        <div className="listing-grid">
          {request.data.results.slice(0, 4).map((project) => <ProjectCard key={project.id} project={project} />)}
        </div>
      ) : <EmptyState icon={FolderOpen} title="No open freelance projects yet" />)}
    </section>
  )
}

export function ProjectField({ name, label, errors, as: Input = 'input', ...props }) {
  const error = fieldError(errors, name)
  return (
    <FormField name={name} label={label} error={error}>
      <Input id={name} name={name} aria-invalid={Boolean(error)}
        aria-describedby={error ? `${name}-error` : undefined} {...props} />
    </FormField>
  )
}

export function StatusFilter({ label, options, params, setParams }) {
  return (
    <FormField name="status-filter" label={label}>
      <select id="status-filter" value={params.get('status') || ''} onChange={(event) => {
        setParams(event.target.value ? { status: event.target.value } : {})
      }}>
        <option value="">All statuses</option>
        {Object.entries(options).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
      </select>
    </FormField>
  )
}
