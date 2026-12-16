import { CircleAlert, Inbox } from 'lucide-react'

export function LoadingState({ subject }) {
  return <p className="request-loading" role="status"><span aria-hidden="true" />Loading {subject}…</p>
}

export function ErrorState({ children, retry }) {
  return (
    <div className="request-error">
      <p className="form-error" role="alert"><CircleAlert size={18} aria-hidden="true" />{children}</p>
      {retry && <button className="button secondary" type="button" onClick={retry}>Try again</button>}
    </div>
  )
}

export function EmptyState({ icon: Icon = Inbox, title, children }) {
  return (
    <div className="empty-state">
      <span className="skill-icon"><Icon size={21} aria-hidden="true" /></span>
      <div><strong>{title}</strong>{children && <p>{children}</p>}</div>
    </div>
  )
}
