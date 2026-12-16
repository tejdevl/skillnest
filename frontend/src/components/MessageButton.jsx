import { useEffect, useRef, useState } from 'react'
import { MessageSquare } from 'lucide-react'
import { useNavigate } from 'react-router'
import { communicationError, openConversation } from '../services/communication'

export function MessageButton({ type, id }) {
  const navigate = useNavigate()
  const pending = useRef(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => () => pending.current?.abort(), [])

  async function open() {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError('')
    try {
      const conversation = await openConversation(type, id, controller.signal)
      if (!controller.signal.aborted) navigate('/messages/' + conversation.id)
    } catch (error) {
      if (!controller.signal.aborted) setError(communicationError(error, 'We couldn’t open this conversation.'))
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return (
    <>
      <button className="button secondary" type="button" onClick={open} disabled={busy}>
        <MessageSquare size={16} aria-hidden="true" /> {busy ? 'Opening…' : 'Message'}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
    </>
  )
}
