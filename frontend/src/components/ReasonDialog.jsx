import { useEffect, useRef, useState } from 'react'
import { useModalFocus } from '../hooks/useModalFocus'
import { jobError } from '../utils/jobFields'
import { FormField, PasswordField } from './FormFields'

export function ReasonDialog({ action, onCancel, onSuccess }) {
  const dialog = useRef(null)
  const request = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useModalFocus(dialog)
  useEffect(() => () => request.current?.abort(), [])

  async function submit(event) {
    event.preventDefault()
    if (action.info || request.current) return
    const fields = new FormData(event.currentTarget)
    const reason = fields.get('reason').trim()
    const confirmation = fields.get('confirmation')
    if (!reason) {
      setError('Enter a reason.')
      return
    }
    if (action.confirmation && confirmation !== action.confirmation) {
      setError('Type the exact value shown to continue.')
      return
    }
    if (action.unretire && fields.get('new_password') !== fields.get('new_password_confirm')) {
      setError('The new account passwords must match.')
      return
    }
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    try {
      const result = await action.submit(reason, controller.signal, confirmation, {
        ...(action.password && { current_password: fields.get('current_password') }),
        ...(action.deadline && { [action.job ? 'deadline' : 'proposal_deadline']: fields.get('deadline') }),
        ...(action.unretire && { new_password: fields.get('new_password'), new_password_confirm: fields.get('new_password_confirm') }),
      })
      if (!controller.signal.aborted) onSuccess(result)
    } catch (error) {
      if (!controller.signal.aborted) setError(jobError(error,
        Object.values(error.response?.data || {}).flat().find(value => typeof value === 'string' && value.length > 1)
        || 'We couldn’t complete this action.'))
    } finally {
      request.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return (
    <dialog ref={dialog} className="company-dialog" aria-labelledby="decision-title" onCancel={(event) => {
      event.preventDefault()
      if (!busy) onCancel()
    }}>
      <form className="account-form" onSubmit={submit}>
        <h2 id="decision-title">{action.title}</h2>
        {action.description && <p className={action.danger ? 'decision-warning' : undefined}>{action.description}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        {action.confirmation && <FormField name="confirmation" label={`Type exactly — ${action.confirmation}`}>
          <input id="confirmation" name="confirmation" required maxLength={254} autoComplete="off" disabled={busy} />
        </FormField>}
        {action.deadline && <FormField name="deadline" label={action.job ? 'Application deadline' : 'Proposal deadline'}>
          <input type="date" name="deadline" id="deadline" required disabled={busy} defaultValue={action.deadline} />
        </FormField>}
        {action.unretire && <>
          <PasswordField name="new_password" label="New account password" autoComplete="new-password" maxLength={128} disabled={busy} />
          <PasswordField name="new_password_confirm" label="Confirm new account password" autoComplete="new-password" maxLength={128} disabled={busy} />
        </>}
        {action.password && <PasswordField name="current_password" label="Your current password" autoComplete="current-password" disabled={busy} />}
        {!action.info && <FormField name="decision-reason" label="Reason">
          <textarea id="decision-reason" name="reason" rows={4} required maxLength={1000} disabled={busy} />
        </FormField>}
        <div className="form-actions">
          <button type="button" className="button secondary" disabled={busy} onClick={onCancel}>{action.info ? 'Close' : 'Cancel'}</button>
          {!action.info && <button type="submit" className={action.danger ? 'button danger-outline' : 'button primary'} disabled={busy}>{busy ? 'Saving…' : action.confirm}</button>}
        </div>
      </form>
    </dialog>
  )
}
