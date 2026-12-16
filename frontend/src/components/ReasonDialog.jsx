import { useEffect, useRef, useState } from 'react'
import { useModalFocus } from '../hooks/useModalFocus'
import { jobError } from '../utils/jobFields'
import { FormField } from './FormFields'

export function ReasonDialog({ action, onCancel, onSuccess }) {
  const dialog = useRef(null)
  const request = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useModalFocus(dialog)
  useEffect(() => () => request.current?.abort(), [])

  async function submit(event) {
    event.preventDefault()
    if (request.current) return
    const fields = new FormData(event.currentTarget)
    const reason = fields.get('reason').trim()
    const confirmation = fields.get('confirmation')
    if (!reason) {
      setError('Enter a reason.')
      return
    }
    if (action.confirmation && confirmation !== action.confirmation) {
      setError('Type the exact listing title to continue.')
      return
    }
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    try {
      const result = await action.submit(reason, controller.signal, confirmation)
      if (!controller.signal.aborted) onSuccess(result)
    } catch (error) {
      if (!controller.signal.aborted) setError(jobError(error, 'We couldn’t complete this action.'))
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
        {action.description && <p>{action.description}</p>}
        {error && <p className="form-error" role="alert">{error}</p>}
        {action.confirmation && <FormField name="confirmation" label="Type the exact listing title">
          <input id="confirmation" name="confirmation" required maxLength={150} disabled={busy} />
        </FormField>}
        <FormField name="decision-reason" label="Reason">
          <textarea id="decision-reason" name="reason" rows={4} required maxLength={1000} disabled={busy} />
        </FormField>
        <div className="form-actions">
          <button type="button" className="button secondary" disabled={busy} onClick={onCancel}>Cancel</button>
          <button type="submit" className="button primary" disabled={busy}>{busy ? 'Saving…' : action.confirm}</button>
        </div>
      </form>
    </dialog>
  )
}
