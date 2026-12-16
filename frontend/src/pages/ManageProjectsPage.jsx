import { useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router'
import { ActionMenu } from '../components/ActionMenu'
import { JobActionDialog } from '../components/JobActionDialog'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { ProjectCard, ProjectField } from '../components/ProjectDisplay'
import { useApiRequest } from '../hooks/useApiRequest'
import { changeProjectStatus, deleteProject, restoreProject, saveProject } from '../services/projects'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { jobError } from '../utils/jobFields'
import { currencyChoices } from '../utils/money'
import { durationInput, moneyInput, projectStatuses, utcToday } from '../utils/projectFields'

const projectActions = {
  OPEN: {
    title: 'Open project for proposals?', confirm: 'Open project',
    description: 'The project will appear publicly and members can submit proposals through the deadline.',
    success: 'Project opened for proposals.',
  },
  CANCELLED: {
    title: 'Cancel this project?', confirm: 'Cancel project', destructive: true,
    description: 'The listing will close and all pending proposals will be rejected. You can still review them in your history.',
    success: 'Project cancelled.',
  },
  ARCHIVED: {
    title: 'Archive this project?', confirm: 'Archive project',
    description: 'The project will move to Archived and keep its proposal and contract history. You can restore eligible projects later.',
    success: 'Project archived.',
  },
}

const projectFilters = [['', 'All statuses'], ...Object.entries(projectStatuses)]
const publicationFields = {
  title: 'Project title', category: 'Category', description: 'Project description', budget_min: 'Minimum budget',
  budget_max: 'Maximum budget', currency: 'Currency code', delivery_days: 'Delivery duration', required_skills: 'Required skills',
}

function canEdit(project) {
  return !project.deleted_at && (project.status === 'DRAFT' || project.status === 'OPEN')
}

function deleteAction(project) {
  const mode = project.deletion.mode
  return {
    title: 'Delete this project?',
    confirm: 'Delete project',
    destructive: true,
    deletedProjectId: project.id,
    description: (
      <>
        <strong className="project-confirmation-title">{project.title}</strong><br />
        {mode === 'permanent'
          ? 'This permanently deletes the project and removes its bookmarks. This action cannot be undone.'
          : 'This removes the listing from project management and discovery. Proposals, contracts, deliveries, messages, reviews and reports stay available through their existing history. The listing cannot be restored.'}
      </>
    ),
    confirmation: { name: 'title', label: 'Type the exact project title to confirm', value: project.title },
    request: (fields) => deleteProject(project.id, fields.get('title'), mode),
    success: ({ mode: result }) => result === 'permanent'
      ? 'Project permanently deleted.'
      : 'Project deleted. Its history is preserved.',
  }
}

function statusAction(project, status) {
  if (status !== 'OPEN' || project.status === 'DRAFT') {
    return { ...projectActions[status], request: () => changeProjectStatus(project.id, status) }
  }

  const today = utcToday()
  const confirm = project.status === 'OPEN' ? 'Extend deadline and reopen' : 'Reopen project'
  return {
    title: `${confirm}?`,
    confirm,
    description: 'The listing will be public through the proposal deadline in UTC. All existing proposals keep their statuses.',
    success: 'Project reopened for proposals.',
    reopens: true,
    fields: (errors, busy) => (
      <>
        <ProjectField name="proposal_deadline" label="Proposal deadline (UTC)" errors={errors}
          type="date" min={today} defaultValue={project.proposal_deadline >= today ? project.proposal_deadline : today}
          required disabled={busy} />
        {Object.entries(publicationFields).filter(([name]) => errors[name]).map(([name, label]) => {
          const message = fieldError(errors, name)
          return (
            <p className="field-error" key={name}>
              <strong>{label}</strong> {typeof message === 'string' ? message : 'Check the saved values for this field.'}
            </p>
          )
        })}
      </>
    ),
    request: (fields) => changeProjectStatus(project.id, status, fields.get('proposal_deadline')),
  }
}

export function ManageProjectsPage() {
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const request = useApiRequest(`projects/mine/?${params}`)
  const counts = useApiRequest('projects/mine/counts/')
  const [notice, setNotice] = useState({ message: location.state?.notice })
  const [action, setAction] = useState(null)
  const activeStatus = params.get('status') || ''

  function updated(message, project) {
    setAction(null)
    setNotice({
      message: typeof message === 'function' ? message(project) : message,
      historyId: project?.mode === 'soft' ? action.deletedProjectId : null,
    })
    const page = Number(params.get('page') || 1)
    if (action.reopens) {
      setParams({ status: 'OPEN' }, { replace: true })
    } else if (page > 1 && request.data?.results.length === 1
      && (action.deletedProjectId || (activeStatus && project.status !== activeStatus))) {
      const previous = new URLSearchParams(params)
      if (page === 2) previous.delete('page')
      else previous.set('page', page - 1)
      setParams(previous, { replace: true })
    }
    request.retry()
    counts.retry()
  }

  return (
    <section className="shell interior company-workspace">
      <Link className="company-back" to="/dashboard"><ArrowLeft size={16} aria-hidden="true" /> Dashboard</Link>
      <div className="workspace-heading">
        <h1 className="listing-section-title">My Freelance Projects</h1>
        <Link className="button primary" to="/dashboard/projects/new">Post a project</Link>
      </div>
      <nav className="company-tabs" aria-label="Project status">
        {projectFilters.map(([status, label]) => {
          const count = status ? counts.data?.status_counts?.[status] : counts.data?.projects
          return (
            <Link key={status} to={{ search: status ? `?status=${status}` : '' }}
              aria-current={status === activeStatus ? 'page' : undefined}>
              {label}{count !== undefined && <span className="company-tab-count">{count}</span>}
            </Link>
          )
        })}
      </nav>
      {counts.error && <JobRequestStatus request={counts} subject="project counts" />}
      {notice.message && (
        <p className="form-notice" role="status">
          {notice.message}{notice.historyId && <> <Link to={`/dashboard/projects/${notice.historyId}/proposals`}>View project history</Link></>}
        </p>
      )}
      <JobRequestStatus request={request} subject="your projects" />
      {request.data && (
        <>
          {!request.data.count && <p>{params.has('status') ? 'No projects match this status.' : 'You haven’t posted a project yet.'}</p>}
          <div className="listing-grid">
            {request.data.results.map((project) => {
              const proposals = `/dashboard/projects/${project.id}/proposals`
              const editor = `/dashboard/projects/${project.id}/edit`
              const reopening = project.status !== 'DRAFT' && project.status_options.includes('OPEN')
                ? statusAction(project, 'OPEN') : null
              const publicListing = !project.is_moderated && project.status === 'OPEN' && project.proposal_deadline >= utcToday()
              const editable = canEdit(project)
              const otherStatuses = project.status_options.filter((status) => status !== 'OPEN' || !reopening)
              return (
                <ProjectCard key={project.id} project={project} to={proposals} detailLabel="Review proposals" status={<>
                  <p><strong>{projectStatuses[project.status]}</strong> · {project.proposal_count} {project.proposal_count === 1 ? 'proposal' : 'proposals'}</p>
                  {project.is_moderated && <span className="job-badge">Hidden by moderation</span>}
                  {project.deletion.reason && <p>{project.deletion.reason}</p>}
                </>}>
                  {editable && !reopening && <Link className="button secondary" to={editor}>Edit project</Link>}
                  {reopening && (
                    <button className="button primary" type="button" onClick={() => setAction(reopening)}>{reopening.confirm}</button>
                  )}
                  {project.contract_id && <Link className="button primary" to={`/dashboard/contracts/${project.contract_id}`}>View contract</Link>}
                  {project.status === 'ARCHIVED' && (
                    <button className="button secondary" type="button" onClick={() => setAction({
                      title: 'Restore this project?', confirm: 'Restore project',
                      description: 'Restore this project to a private status. Its proposal and contract history will stay intact.',
                      request: () => restoreProject(project.id),
                      success: (restored) => `Project restored to ${projectStatuses[restored.status].toLowerCase()}.`,
                    })}>Restore project</button>
                  )}
                  {(publicListing || (editable && reopening) || otherStatuses.length > 0 || project.deletion.mode) && (
                    <ActionMenu label={project.title}>
                      {publicListing && <Link to={`/projects/${project.id}`}>View listing</Link>}
                      {editable && reopening && <Link to={editor}>Edit project</Link>}
                      {otherStatuses.map((status) => {
                        const nextAction = statusAction(project, status)
                        return <button type="button" key={status} onClick={() => setAction(nextAction)}>{nextAction.confirm}</button>
                      })}
                      {project.deletion.mode && (
                        <button type="button" className="action-menu-danger" onClick={() => setAction(deleteAction(project))}>Delete project</button>
                      )}
                    </ActionMenu>
                  )}
                </ProjectCard>
              )
            })}
          </div>
          <JobPagination data={request.data} params={params} setParams={setParams} />
        </>
      )}
      {action && <JobActionDialog action={action} onCancel={() => setAction(null)} onSuccess={updated} />}
    </section>
  )
}

function ProjectForm({ project, currencies }) {
  const navigate = useNavigate()
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const fixedBudget = Boolean(project?.proposal_count)
  const choices = currencyChoices(currencies.codes)
  const needsCurrency = Boolean(project && !Object.hasOwn(choices, project.currency))
  const currency = project?.currency ?? currencies.default
  const expiredOpen = project?.status === 'OPEN' && project.proposal_deadline < utcToday()

  async function submit(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    for (const name of Object.keys(fields)) fields[name] = fields[name].trim()
    const validation = {}
    for (const [name, message] of [
      ['title', 'Enter a project title.'], ['category', 'Enter a category.'], ['description', 'Describe the project.'],
    ]) {
      if (!fields[name]) validation[name] = message
    }
    fields.required_skills = fields.required_skills.split(',').map((value) => value.trim()).filter(Boolean)
    if (fields.required_skills.length > 20 || fields.required_skills.some((value) => value.length > 60)) {
      validation.required_skills = 'Enter up to 20 skills of 60 characters or fewer each.'
    }
    if (!fixedBudget && Number(fields.budget_max) < Number(fields.budget_min)) {
      validation.budget_max = 'Maximum budget must be at least the minimum.'
    }
    if (fields.proposal_deadline && fields.proposal_deadline < utcToday() && fields.proposal_deadline !== project?.proposal_deadline) {
      validation.proposal_deadline = 'Enter a deadline of today or later (UTC).'
    }
    if (Object.keys(validation).length) {
      setErrors({ ...validation, form: 'Check the highlighted fields.' })
      return
    }
    setErrors({})
    setSaving(true)
    try {
      await saveProject(project?.id, fields)
      navigate('/dashboard/projects', {
        replace: true,
        state: { notice: project ? 'Project updated.' : 'Draft saved. Open it for proposals when you’re ready.' },
      })
    } catch (error) {
      setErrors(getFormErrors(error, jobError(error, error.response?.status === 400
        ? 'Check the highlighted fields.' : 'We couldn’t save the project.')))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="account-panel company-form-panel">
      <h1>{project ? 'Edit project' : 'Post a project'}</h1>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <form onSubmit={submit}>
        <fieldset className="account-form company-form-fields" disabled={saving}>
          <div className="form-columns">
            <ProjectField name="title" label="Project title" errors={errors} required maxLength={150} defaultValue={project?.title} />
            <ProjectField name="category" label="Category" errors={errors} required maxLength={80} defaultValue={project?.category} />
          </div>
          <ProjectField name="description" label="Project description" as="textarea" errors={errors} required maxLength={8000}
            rows={6} defaultValue={project?.description} />
          <ProjectField name="required_skills" label="Required skills (comma separated)" errors={errors} maxLength={1220}
            placeholder="React, Figma" defaultValue={project?.required_skills.join(', ')} />
          <div className="form-columns">
            <ProjectField name="budget_min" label="Minimum budget" errors={errors} required disabled={fixedBudget}
              defaultValue={project?.budget_min} {...moneyInput} />
            <ProjectField name="budget_max" label="Maximum budget" errors={errors} required disabled={fixedBudget}
              defaultValue={project?.budget_max} {...moneyInput} />
            <ProjectField name="currency" label="Currency" as="select" errors={errors} required disabled={fixedBudget}
              defaultValue={needsCurrency && !fixedBudget ? '' : currency}>
              {needsCurrency && <option value={fixedBudget ? currency : ''} disabled>
                {fixedBudget ? `Unrecognized currency (${currency})` : `Replace ${currency} with a valid currency`}
              </option>}
              {Object.entries(choices).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
            </ProjectField>
            <ProjectField name="delivery_days" label="Delivery duration in days" errors={errors} required
              defaultValue={project?.delivery_days} {...durationInput} />
          </div>
          {fixedBudget && <p className="job-form-help">Budget and currency are fixed once a proposal has been submitted.</p>}
          <ProjectField name="proposal_deadline" label="Proposal deadline (UTC)" errors={errors} type="date" required disabled={expiredOpen}
            defaultValue={project?.proposal_deadline}
            min={project?.proposal_deadline && project.proposal_deadline < utcToday() ? project.proposal_deadline : utcToday()} />
          {expiredOpen && project.status_options.includes('OPEN') && (
            <p className="job-form-help">Use <Link to="/dashboard/projects?status=OPEN">Extend deadline and reopen</Link> to set a new deadline.</p>
          )}
          <div className="form-actions">
            <button className="button primary" type="submit">{saving ? 'Saving…' : project ? 'Save changes' : 'Save draft'}</button>
            <Link className="button secondary" to="/dashboard/projects">Back to My Freelance Projects</Link>
          </div>
        </fieldset>
      </form>
    </div>
  )
}

export function ProjectEditorPage() {
  const { id } = useParams()
  const request = useApiRequest(id ? `projects/mine/${encodeURIComponent(id)}/` : null)
  const project = request.data
  const canShowForm = !id || (project && canEdit(project))
  const currencies = useApiRequest(canShowForm ? 'projects/currencies/' : null)
  return (
    <section className="shell interior account-workspace">
      <Link className="company-back" to="/dashboard/projects"><ArrowLeft size={16} aria-hidden="true" /> My Freelance Projects</Link>
      <JobRequestStatus request={request} subject="project" />
      {canShowForm && <JobRequestStatus request={currencies} subject="currency options" />}
      {canShowForm && currencies.data && <ProjectForm key={id || 'new'} project={project} currencies={currencies.data} />}
      {project && !canEdit(project) && (
        <p role="alert">{project.deleted_at ? 'This project has been deleted.' : 'Only drafts and open projects can be edited.'}</p>
      )}
    </section>
  )
}
