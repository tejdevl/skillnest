import { createContext, useContext } from 'react'
import { useAuth } from './AuthContext'
import { usePolledRequest } from '../hooks/useVisiblePolling'
import { unreadMessages, unreadNotifications } from '../services/communication'

const CommunicationContext = createContext(null)

export function CommunicationProvider({ children }) {
  const { user } = useAuth()
  const messages = usePolledRequest(user?.id, unreadMessages)
  const notifications = usePolledRequest(user?.id, unreadNotifications)
  return (
    <CommunicationContext.Provider value={{
      messageCount: messages.data?.unread_count,
      notificationCount: notifications.data?.unread_count,
      refreshMessages: messages.refresh,
      refreshNotifications: notifications.refresh,
    }}>
      {children}
    </CommunicationContext.Provider>
  )
}

export function useCommunication() {
  return useContext(CommunicationContext)
}
