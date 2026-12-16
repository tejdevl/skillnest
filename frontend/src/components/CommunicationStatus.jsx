import { communicationError } from '../services/communication'
import { displayDateTime } from '../utils/dates'
import { ErrorState, LoadingState } from './PageStatus'

export function CommunicationTime({ value, label }) {
  return <time dateTime={value}>{label && `${label} `}{displayDateTime(value)}</time>
}

export function UnreadBadge({ count }) {
  return count > 0 && <span className="unread-badge" aria-label={count + ' unread'}>{count > 99 ? '99+' : count}</span>
}

export function CommunicationStatus({ request, subject }) {
  if (request.loading) return <LoadingState subject={subject} />
  if (!request.error) return null
  return (
    <ErrorState retry={request.error.response?.status === 404 ? undefined : request.refresh}>
      {communicationError(request.error, 'We couldn’t load ' + subject + '.')}
    </ErrorState>
  )
}
