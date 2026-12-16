import { useRef, useState } from 'react'
import { useModalFocus } from '../hooks/useModalFocus'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { jobError } from '../utils/jobFields'
import { FormField } from './FormFields'

export function JobActionDialog({ action, onCancel, onSuccess }) {
  const dialog = useRef(null)
  const pending = useRef(false)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState({})
  const [confirmationText, setConfirmationText] = useState('')
  const confirmation = action.confirmation
  const confirmed = !confirmation || confirmationText === confirmation.value
  const confirmationError = confirmation && fieldError(errors, confirmation.name)

  useModalFocus(dialog)

  async function submit(event) {
    event.preventDefault()
    if (pending.current || !confirmed) return
    const fields = new FormData(event.currentTarget)
    pending.current = true
    setBusy(true)
    setErrors({})
    try {
      const response = await action.request(fields)
      onSuccess(action.success, response?.data)
    } catch (requestError) {
      const fallback = jobError(requestError, 'We couldn’t complete this action. Try again.')
      const message = requestError.response?.status === 400 ? 'Check the details below.' : fallback
      setErrors(action.fields || confirmation ? getFormErrors(requestError, message) : { form: fallback })
      pending.current = false
      setBusy(false)
    }
  }

  return (
    <dialog className="company-dialog" ref={dialog} aria-labelledby="job-dialog-title"
      aria-describedby="job-dialog-description" onCancel={(event) => {
        event.preventDefault()
        if (!pending.current) onCancel()
      }}>
      <form className="account-form" onSubmit={submit} aria-busy={busy}>
        <h2 id="job-dialog-title">{action.title}</h2>
        <p id="job-dialog-description">{action.description}</p>
        {errors.form && <p className="form-error" role="alert">{errors.form}</p>}
        {action.fields?.(errors, busy)}
        {confirmation && (
          <FormField name="action-confirmation" label={confirmation.label} error={confirmationError}>
            <textarea id="action-confirmation" name={confirmation.name} value={confirmationText} rows={1}
              autoComplete="off" spellCheck={false} disabled={busy} aria-invalid={Boolean(confirmationError)}
              aria-describedby={confirmationError ? 'action-confirmation-error' : undefined}
              onChange={(event) => setConfirmationText(event.target.value)} />
          </FormField>
        )}
        <div className="form-actions">
          <button type="button" className="button secondary" onClick={onCancel} disabled={busy}>Cancel</button>
          <button type="submit" className={`button ${action.destructive ? 'danger' : 'primary'}`} disabled={busy || !confirmed}>
            {busy ? 'Working…' : action.confirm}
          </button>
        </div>
      </form>
    </dialog>
  )
}
