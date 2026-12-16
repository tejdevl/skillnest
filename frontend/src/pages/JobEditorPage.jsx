import { useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { FormField } from '../components/FormFields'
import { JobRequestStatus } from '../components/JobDisplay'
import { useApiRequest } from '../hooks/useApiRequest'
import { useCompanyRequest } from '../hooks/useCompanyRequest'
import { saveJobPosting } from '../services/jobs'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { employmentTypes, jobError, workModes } from '../utils/jobFields'

const salaryPeriodOptions = { HOURLY: 'Hourly', MONTHLY: 'Monthly', YEARLY: 'Yearly' }

function CompanyPicker({ initialCompany, error }) {
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState(initialCompany?.slug || '')
  const request = useCompanyRequest(`mine/?status=active&page=${page}`)
  const companies = request.data?.results ?? []
  const showInitial = initialCompany && !companies.some(({ slug }) => slug === initialCompany.slug)

  function changePage(value) {
    setSelected('')
    setPage(value)
  }

  return (
    <div>
      <FormField name="company" label="Company" error={error}>
        <select id="company" name="company" required value={selected} aria-invalid={Boolean(error)}
          aria-describedby={error ? 'company-error' : undefined} onChange={(event) => setSelected(event.target.value)}>
          <option value="">Choose an active company</option>
          {showInitial && <option value={initialCompany.slug}>{initialCompany.name}</option>}
          {companies.map(({ slug, name }) => <option key={slug} value={slug}>{name}</option>)}
        </select>
      </FormField>
      <JobRequestStatus request={request} subject="active companies" />
      {request.data?.count === 0 && <p><Link to="/dashboard/companies">Register or restore a company</Link> to post a job.</p>}
      {(request.data?.previous || request.data?.next) && (
        <div className="job-actions company-picker-pages">
          <button className="button secondary" type="button" disabled={!request.data.previous}
            onClick={() => changePage(page - 1)}>Previous companies</button>
          <button className="button secondary" type="button" disabled={!request.data.next}
            onClick={() => changePage(page + 1)}>Next companies</button>
        </div>
      )}
    </div>
  )
}

const utcToday = () => new Date().toISOString().slice(0, 10)

function JobForm({ job, company }) {
  const navigate = useNavigate()
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const defaults = { experience: 0, vacancies: 1, ...job, required_skills: job?.required_skills.join(', ') }

  async function submit(event) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    Object.keys(fields).forEach((key) => { fields[key] = fields[key].trim() })
    const validation = {}
    for (const [name, label] of [['title', 'a title'], ['location', 'a location'], ['description', 'a description'], ['requirements', 'the requirements']]) {
      if (!fields[name]) validation[name] = `Enter ${label}.`
    }
    if (!fields.deadline || (fields.deadline < utcToday() && fields.deadline !== job?.deadline)) {
      validation.deadline = 'Enter a deadline of today or later (UTC).'
    }
    fields.required_skills = fields.required_skills.split(',').map((value) => value.trim()).filter(Boolean)
    if (fields.required_skills.length > 20 || fields.required_skills.some((value) => value.length > 60)) {
      validation.required_skills = 'Enter up to 20 skills with no more than 60 characters each.'
    }
    if (fields.salary_min || fields.salary_max || fields.currency || fields.salary_period) {
      if (!fields.salary_min) validation.salary_min = 'Enter the minimum salary.'
      if (!fields.salary_max) validation.salary_max = 'Enter the maximum salary.'
      else if (Number(fields.salary_max) < Number(fields.salary_min)) validation.salary_max = 'Maximum must be at least the minimum.'
      if (!/^[A-Za-z]{3}$/.test(fields.currency)) validation.currency = 'Enter a three-letter currency code.'
      if (!fields.salary_period) validation.salary_period = 'Select a salary period.'
    }
    if (Object.keys(validation).length) {
      setErrors({ ...validation, form: 'Check the highlighted fields.' })
      return
    }
    fields.salary_min = fields.salary_min || null
    fields.salary_max = fields.salary_max || null
    setSaving(true)
    setErrors({})
    try {
      await saveJobPosting(job?.id, fields)
      navigate('/dashboard/jobs', {
        replace: true, state: { notice: job ? 'Job updated.' : 'Draft created. Publish it from Manage jobs when it is ready.' },
      })
    } catch (error) {
      setErrors(getFormErrors(error, jobError(error, error.response?.status === 400
        ? 'Check the highlighted fields.' : 'We couldn’t save this job. Try again.')))
    } finally {
      setSaving(false)
    }
  }

  function field(name, label, Input, props = {}, children) {
    const error = fieldError(errors, name)
    return (
      <FormField name={name} label={label} error={error}>
        <Input id={name} name={name} defaultValue={defaults[name] ?? ''} aria-invalid={Boolean(error)}
          aria-describedby={error ? `${name}-error` : undefined} {...props}>{children}</Input>
      </FormField>
    )
  }

  function choices(name, label, options, required = false) {
    return field(name, label, 'select', { required }, (
      <>
        <option value="">Select {label.toLowerCase()}</option>
        {Object.entries(options).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </>
    ))
  }

  return (
    <div className="account-panel company-form-panel">
      <h1>{job ? 'Edit job' : 'Post a job'}</h1>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <form onSubmit={submit}>
        <fieldset className="account-form company-form-fields" disabled={saving}>
          {job ? <p className="job-form-company">Company: <strong>{job.company.name}</strong></p>
            : <CompanyPicker initialCompany={company} error={fieldError(errors, 'company')} />}
          <div className="form-columns">
            {field('title', 'Job title', 'input', { required: true, maxLength: 150 })}
            {field('location', 'Location', 'input', { required: true, maxLength: 150 })}
            {choices('work_mode', 'Work mode', workModes, true)}
            {choices('employment_type', 'Employment type', employmentTypes, true)}
            {field('experience', 'Minimum experience in years', 'input', { type: 'number', required: true, min: 0, max: 32767 })}
            {field('vacancies', 'Vacancies', 'input', { type: 'number', required: true, min: 1, max: 32767 })}
          </div>
          {field('description', 'Job description', 'textarea', { required: true, maxLength: 8000, rows: 6 })}
          {field('requirements', 'Requirements', 'textarea', { required: true, maxLength: 8000, rows: 5 })}
          {field('required_skills', 'Required skills (comma separated)', 'input', { maxLength: 1220, placeholder: 'React, JavaScript' })}
          <div className="form-columns">
            {field('salary_min', 'Minimum salary', 'input', { type: 'number', min: 0, max: 9999999999.99, step: 0.01 })}
            {field('salary_max', 'Maximum salary', 'input', { type: 'number', min: 0, max: 9999999999.99, step: 0.01 })}
            {field('currency', 'Currency code', 'input', { maxLength: 3, placeholder: 'INR' })}
            {choices('salary_period', 'Salary period', salaryPeriodOptions)}
          </div>
          <p className="job-form-help">Leave all salary fields blank to keep salary undisclosed.</p>
          {field('deadline', 'Application deadline (UTC)', 'input', {
            type: 'date', required: true, min: job?.deadline && job.deadline < utcToday() ? job.deadline : utcToday(),
          })}
          <div className="form-actions">
            <button className="button primary" type="submit" disabled={saving}>
              {saving ? 'Saving…' : job ? 'Save changes' : 'Save draft'}
            </button>
            <Link className="button secondary" to="/dashboard/jobs">Cancel</Link>
          </div>
        </fieldset>
      </form>
    </div>
  )
}

export function JobEditorPage() {
  const { id } = useParams()
  const [params] = useSearchParams()
  const slug = !id && params.get('company')
  const request = useApiRequest(id ? `jobs/mine/${encodeURIComponent(id)}/` : null)
  const companyRequest = useCompanyRequest(slug ? `mine/${encodeURIComponent(slug)}/` : null)
  const job = request.data
  const canEdit = job?.company_active && job.status !== 'ARCHIVED'
  return (
    <section className="shell interior account-workspace">
      <Link className="company-back" to="/dashboard/jobs"><ArrowLeft size={16} aria-hidden="true" /> Manage jobs</Link>
      <JobRequestStatus request={request} subject="job" />
      {job && !canEdit && <p role="alert">Archived jobs and jobs at archived companies are read-only.</p>}
      {(!id || canEdit) && !companyRequest.loading && (
        <JobForm key={id || slug} job={job} company={companyRequest.data?.is_active ? companyRequest.data : undefined} />
      )}
    </section>
  )
}
