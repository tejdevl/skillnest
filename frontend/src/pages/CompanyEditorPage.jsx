import { useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { CompanyRequestStatus } from '../components/CompanyDisplay'
import { FormField } from '../components/FormFields'
import { useCompanyRequest } from '../hooks/useCompanyRequest'
import { saveCompany } from '../services/companies'
import { companySizes, isCompanyWebsite } from '../utils/companyFields'
import { fieldError, getFormErrors } from '../utils/formErrors'

const imageFields = [['logo', 'Logo'], ['cover_image', 'Cover image']]
const imageTypes = ['image/jpeg', 'image/png', 'image/webp']

function CompanyImageInput({ name, label, original, file, onChange, error }) {
  const [preview, setPreview] = useState(null)

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const image = file === undefined ? original : file && preview
  return (
    <FormField name={name} label={label} error={error}>
      {image && <img className={`company-upload-preview ${name === 'logo' ? 'company-upload-logo' : ''}`}
        src={image} alt={`${label} preview`} />}
      <input id={name} type="file" accept={imageTypes.join(',')} aria-invalid={Boolean(error)}
        aria-describedby={error ? `${name}-error company-image-help` : 'company-image-help'}
        onChange={(event) => {
          const selected = event.currentTarget.files[0]
          if (selected) onChange(name, selected)
          event.currentTarget.value = ''
        }} />
      {file && <small className="company-filename">{file.name}</small>}
      {error && <button className="button secondary" type="button" onClick={() => onChange(name, undefined)}>Clear selection</button>}
      {image && <button className="button secondary" type="button" onClick={() => onChange(name, null)}>Remove {label.toLowerCase()}</button>}
    </FormField>
  )
}

function CompanyForm({ company }) {
  const slug = company?.slug
  const navigate = useNavigate()
  const [files, setFiles] = useState({})
  const [fileErrors, setFileErrors] = useState({})
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const currentYear = new Date().getUTCFullYear()

  function selectImage(name, file) {
    let message = ''
    if (file?.type && !imageTypes.includes(file.type)) message = 'Choose a JPEG, PNG, or WebP image.'
    else if (file?.size > 5 * 1024 * 1024) message = 'Choose an image no larger than 5 MB.'
    setFileErrors((previous) => ({ ...previous, [name]: message }))
    setErrors((previous) => ({ ...previous, [name]: undefined }))
    if (!message) setFiles((previous) => ({ ...previous, [name]: file }))
  }

  async function submit(event) {
    event.preventDefault()
    if (Object.values(fileErrors).some(Boolean)) return
    const fields = new FormData(event.currentTarget)
    const validation = {}
    for (const [name, label] of [['name', 'a company name'], ['industry', 'an industry'], ['location', 'a location']]) {
      const value = fields.get(name).trim()
      if (!value) validation[name] = `Enter ${label}.`
      fields.set(name, value)
    }
    const foundedYear = fields.get('founded_year')
    if (foundedYear && (!/^[0-9]{4}$/.test(foundedYear) || Number(foundedYear) < 1000 || Number(foundedYear) > currentYear)) {
      validation.founded_year = `Enter a four-digit year from 1000 to ${currentYear}.`
    }
    const website = fields.get('website').trim()
    if (website && !isCompanyWebsite(website)) validation.website = 'Enter a valid HTTP or HTTPS URL.'
    fields.set('website', website)
    if (Object.keys(validation).length) {
      setErrors({ ...validation, form: 'Check the highlighted fields.' })
      return
    }
    for (const [name, file] of Object.entries(files)) {
      if (file !== undefined) fields.set(name, file ?? '')
    }
    setErrors({})
    setSaving(true)
    try {
      await saveCompany(slug, fields)
      navigate('/dashboard/companies', {
        replace: true, state: { notice: slug ? 'Company saved.' : 'Company registered.' },
      })
    } catch (error) {
      const message = error.response?.status === 400
        ? 'Check the highlighted fields.'
        : 'We couldn’t save this company. Check that it is still active and try again.'
      setErrors(getFormErrors(error, message))
    } finally {
      setSaving(false)
    }
  }

  function field(name, label, Input, props, children) {
    const error = fieldError(errors, name)
    return (
      <FormField name={name} label={label} error={error}>
        <Input id={name} name={name} defaultValue={company?.[name] ?? ''}
          aria-invalid={Boolean(error)} aria-describedby={error ? `${name}-error` : undefined} {...props}>
          {children}
        </Input>
      </FormField>
    )
  }

  return (
    <div className="account-panel company-form-panel">
      <h1>{slug ? 'Edit company' : 'Register company'}</h1>
      <p>Name, industry, and location are required.</p>
      {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
      <form onSubmit={submit} noValidate>
        <fieldset className="account-form company-form-fields" disabled={saving}>
          {field('name', 'Company name', 'input', { required: true, maxLength: 150, autoComplete: 'organization' })}
          <div className="form-columns">
            {field('industry', 'Industry', 'input', { required: true, maxLength: 100 })}
            {field('location', 'Location', 'input', { required: true, maxLength: 150 })}
            {field('company_size', 'Company size', 'select', {}, <>
              <option value="">Select company size</option>
              {Object.entries(companySizes).map(([size, label]) => <option key={size} value={size}>{label}</option>)}
            </>)}
            {field('founded_year', 'Founded year', 'input', { inputMode: 'numeric', placeholder: 'YYYY' })}
          </div>
          {field('website', 'Website', 'input', { type: 'url', maxLength: 200, placeholder: 'https://example.com' })}
          {field('description', 'Description', 'textarea', { maxLength: 5000 })}
          <div>
            <p id="company-image-help">Still JPEG, PNG, or WebP, up to 5 MB and 12 megapixels per image.</p>
            <div className="form-columns company-image-inputs">
              {imageFields.map(([name, label]) => <CompanyImageInput key={name} name={name} label={label}
                file={files[name]} original={company?.[name]} onChange={selectImage}
                error={fileErrors[name] || fieldError(errors, name)} />)}
            </div>
          </div>
          <div className="form-actions">
            <button className="button primary" type="submit" disabled={Object.values(fileErrors).some(Boolean)}>
              {saving ? 'Saving…' : slug ? 'Save company' : 'Register company'}
            </button>
            <Link className="button secondary" to="/dashboard/companies">Cancel</Link>
          </div>
        </fieldset>
      </form>
    </div>
  )
}

export function CompanyEditorPage() {
  const { slug } = useParams()
  const request = useCompanyRequest(slug ? `mine/${encodeURIComponent(slug)}/` : null)
  return (
    <section className="shell interior account-workspace">
      <Link className="company-back" to="/dashboard/companies"><ArrowLeft size={16} aria-hidden="true" /> Your companies</Link>
      <CompanyRequestStatus request={request} />
      {request.data && !request.data.is_active && <p role="alert">Restore this company from Your companies before editing it.</p>}
      {(!slug || request.data?.is_active) && <CompanyForm key={slug} company={request.data} />}
    </section>
  )
}
