import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useCommunication } from '../context/CommunicationContext'
import { usePolledRequest } from '../hooks/useVisiblePolling'
import { communicationError, listNotifications, readAllNotifications, readNotification } from '../services/communication'
import { CommunicationStatus, CommunicationTime } from './CommunicationStatus'
import { EmptyState } from './PageStatus'

export function notificationDestination({ type, id, is_owner, job_id, project_id }) {
  switch (type) {
    case 'application':
      return (is_owner ? '/dashboard/jobs/' + job_id + '/applicants' : '/dashboard/applications') + '?application=' + id
    case 'proposal':
      return (is_owner ? '/dashboard/projects/' + project_id + '/proposals' : '/dashboard/proposals') + '?proposal=' + id
    case 'contract': return '/dashboard/contracts/' + id
    case 'conversation': return '/messages/' + id
  }
}

const statusLabels = { SHORTLISTED: 'Shortlisted', ACCEPTED: 'Accepted', REJECTED: 'Rejected', WITHDRAWN: 'Withdrawn' }

export function NotificationFeed({ userId, page = 1, compact = false, onNavigate, pagination }) {
  const { notificationCount, refreshNotifications } = useCommunication()
  const request = usePolledRequest(userId + ':' + page, (signal) => listNotifications(page, signal))
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const pending = useRef(null)
  const unreadOnPage = request.data?.results.some((item) => !item.read_at)

  useEffect(() => () => pending.current?.abort(), [])

  async function markAll() {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await readAllNotifications(controller.signal)
      if (!controller.signal.aborted) {
        setNotice('All notifications marked as read.')
        request.refresh()
        refreshNotifications()
      }
    } catch (error) {
      if (!controller.signal.aborted) setError(communicationError(error, 'We couldn’t mark your notifications as read.'))
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  async function follow(event, item) {
    if (event.metaKey || event.altKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
    event.preventDefault()
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError('')
    try {
      if (!item.read_at) {
        await readNotification(item.id, controller.signal)
        if (controller.signal.aborted) return
        request.refresh()
        refreshNotifications()
      }
      onNavigate?.()
      navigate(notificationDestination(item.subject))
    } catch (error) {
      if (!controller.signal.aborted) setError(communicationError(error, 'We couldn’t open this notification.'))
    } finally {
      pending.current = null
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  const items = request.data?.results
  return (
    <>
      <button className="button secondary mark-notifications" type="button" onClick={markAll}
        disabled={busy || (!notificationCount && !unreadOnPage)}>Mark all as read</button>
      {error && <p className="form-error" role="alert">{error}</p>}
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <CommunicationStatus request={request} subject="your notifications" />
      {request.data?.count === 0 && <EmptyState title="No notifications yet" />}
      <ul className="channel-list notification-list">
        {(compact ? items?.slice(0, 5) : items)?.map((item) => (
          <li key={item.id}>
            <Link className={item.read_at ? undefined : 'is-unread'} to={notificationDestination(item.subject)} onClick={(event) => follow(event, item)}>
              <span className="channel-heading">
                <strong>{item.title}</strong>
                {!item.read_at && <span className="unread-dot" aria-label="Unread" />}
              </span>
              <span>{item.subject.title}{item.status && ' · ' + statusLabels[item.status]}</span>
              <CommunicationTime value={item.created_at} label="Received" />
            </Link>
          </li>
        ))}
      </ul>
      {request.data && pagination?.(request.data)}
    </>
  )
}
