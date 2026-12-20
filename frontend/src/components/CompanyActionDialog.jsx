import { useRef, useState } from 'react'
import { useModalFocus } from '../hooks/useModalFocus'
import { archiveCompany, permanentlyDeleteCompany, restoreCompany } from '../services/companies'
import { FormField } from './FormFields'

const actions = {
  archive: {
    title: 'Archive company',
    confirm: 'Confirm archive',
    description: 'Archiving hides this company from the public directory. You can restore it later.',
    progress: 'Archiving…',
    success: 'Company archived.',
    request: archiveCompany,
  },
  restore: {
    title: 'Restore company',
    confirm: 'Confirm restore',
    description: 'Restoring makes this company visible in the public directory again.',
    progress: 'Restoring…',
    success: 'Company restored.',
    request: restoreCompany,
  },
  delete: {
    title: 'Delete company permanently',
    confirm: 'Delete permanently',
    description: 'This permanently removes the company and its unshared uploads. This action cannot be undone.',
    progress: 'Deleting…',
    success: 'Company permanently deleted.',
    request: permanentlyDeleteCompany,
  },
}

export function CompanyActionDialog({ action, company, onCancel, onSuccess }) {
  const dialogRef = useRef(null)
  const [confirmation, setConfirmation] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const archiveInstead = action === 'delete' && company.is_active
  const blocked = action === 'delete' && Boolean(company.is_moderated || company.job_count || company.report_count)
  const info = blocked && !archiveInstead
  const details = actions[archiveInstead ? 'archive' : action]
  const permanent = action === 'delete' && !archiveInstead && !blocked
  const companyName = company.name.trim()
  const expected = companyName || company.slug
  const confirmed = !permanent || confirmation === expected

  useModalFocus(dialogRef)

  async function submit(event) {
    event.preventDefault()
    if (info || busy || !confirmed) return
    setError('')
    setBusy(true)
    try {
      await details.request(company.slug)
      onSuccess(details.success)
    } catch (requestError) {
      const response = requestError.response
      const detail = response?.data?.detail
      setError(response?.status < 500 && typeof detail === 'string'
        ? detail : 'We couldn’t complete this action. Try again.')
      setBusy(false)
    }
  }

  return (
    <dialog className="company-dialog" ref={dialogRef} aria-labelledby="company-dialog-title"
      aria-describedby="company-dialog-description" onCancel={(event) => {
        event.preventDefault()
        if (!busy) onCancel()
      }}>
      <form className="account-form" onSubmit={submit} aria-busy={busy}>
        <h2 id="company-dialog-title">{details.title}</h2>
        <p id="company-dialog-description" className={action === 'delete' ? 'decision-warning' : undefined}>
          <strong>{expected}</strong><br />
          {archiveInstead && 'Only archived companies can be deleted. '}
          {blocked && 'Permanent deletion is blocked by ' + [
            company.job_count && company.job_count + (company.job_count === 1 ? ' linked job' : ' linked jobs'),
            company.report_count && company.report_count + (company.report_count === 1 ? ' report' : ' reports'),
            company.is_moderated && 'a moderation hold',
          ].filter(Boolean).join(', ') + '. '}
          {!info && details.description}
        </p>
        {permanent && (
          <FormField name="company-confirmation" label={`Type the company ${companyName ? 'name' : 'slug'} to confirm`}>
            <input id="company-confirmation" value={confirmation} autoComplete="off" disabled={busy}
              onChange={(event) => setConfirmation(event.target.value)} />
          </FormField>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="form-actions">
          <button type="button" className="button secondary" disabled={busy} onClick={onCancel}>{info ? 'Close' : 'Cancel'}</button>
          {!info && <button type="submit" className={`button ${permanent ? 'danger' : 'primary'}`} disabled={busy || !confirmed}>
            {busy ? details.progress : archiveInstead ? 'Archive instead' : details.confirm}
          </button>}
        </div>
      </form>
    </dialog>
  )
}
