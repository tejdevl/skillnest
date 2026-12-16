import { useEffect, useRef, useState } from 'react'
import { Bell, MessageSquare } from 'lucide-react'
import { Link, NavLink, useLocation } from 'react-router'
import { useCommunication } from '../context/CommunicationContext'
import { UnreadBadge } from './CommunicationStatus'
import { NotificationFeed } from './NotificationFeed'

export function CommunicationNav({ userId }) {
  const { messageCount, notificationCount } = useCommunication()
  const location = useLocation()
  const [openOn, setOpenOn] = useState(null)
  const open = openOn === location
  const dropdown = useRef(null)
  const button = useRef(null)

  useEffect(() => {
    if (!open) return
    function outside(event) {
      if (!dropdown.current?.contains(event.target)) setOpenOn(null)
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setOpenOn(null)
        button.current?.focus()
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [open])

  return (
    <div className="communication-nav">
      <NavLink className="communication-icon" to="/messages" title="Messages"
        aria-label={'Messages' + (messageCount ? ', ' + messageCount + ' unread' : '')}>
        <MessageSquare size={20} aria-hidden="true" /><UnreadBadge count={messageCount} />
      </NavLink>
      <div className="notification-dropdown" ref={dropdown}>
        <button ref={button} type="button" className="communication-icon" title="Notifications" aria-expanded={open}
          aria-controls={open ? 'notification-dropdown' : undefined}
          aria-label={'Notifications' + (notificationCount ? ', ' + notificationCount + ' unread' : '')}
          onClick={() => setOpenOn(open ? null : location)}>
          <Bell size={20} aria-hidden="true" /><UnreadBadge count={notificationCount} />
        </button>
        {open && (
          <section className="notification-popover listing" id="notification-dropdown" aria-labelledby="notification-popover-title">
            <h2 id="notification-popover-title">Notifications</h2>
            <NotificationFeed userId={userId} compact onNavigate={() => setOpenOn(null)} />
            <Link className="all-notifications" to="/notifications" onClick={() => setOpenOn(null)}>View all notifications</Link>
          </section>
        )}
      </div>
    </div>
  )
}
