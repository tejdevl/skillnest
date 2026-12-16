import { useState } from 'react'
import { Flag } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { api } from '../services/api'
import { ReasonDialog } from './ReasonDialog'

export function ReportButton({ type, id, compact = false }) {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [sent, setSent] = useState(false)
  if (!user) return null
  if (sent) return <span className="report-sent" role="status">Report sent</span>
  const label = 'Report ' + type
  return (
    <>
      <button className={compact ? 'report-inline' : 'button secondary'} type="button" onClick={() => setOpen(true)}>
        <Flag size={14} aria-hidden="true" /> {label}
      </button>
      {open && <ReasonDialog
        action={{
          title: label,
          description: 'Describe what the moderation team should review.',
          confirm: 'Submit report',
          submit: (reason, signal) => api.post('reports/', { target_type: type, target_id: id, reason }, { signal }),
        }}
        onCancel={() => setOpen(false)}
        onSuccess={() => { setSent(true); setOpen(false) }}
      />}
    </>
  )
}
