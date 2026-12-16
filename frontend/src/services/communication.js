import { api } from './api'

const inbox = 'messages/conversations/'
const alerts = 'notifications/'
const thread = (id) => inbox + encodeURIComponent(id) + '/'
const request = (path, config) => api.get(path, config).then(({ data }) => data)

export const listConversations = (page, signal) => request(inbox, { params: { page }, signal })
export const conversationDetails = (id, signal) => request(thread(id), { signal })
export const listMessages = (id, cursor, signal) => request(thread(id) + 'messages/', { params: { cursor }, signal })
export const unreadMessages = (signal) => request('messages/unread-count/', { signal })
export const unreadNotifications = (signal) => request(alerts + 'unread-count/', { signal })
export const listNotifications = (page, signal) => request(alerts, { params: { page }, signal })
export const openConversation = (type, id, signal) =>
  api.post(inbox, { context_type: type, context_id: id }, { signal }).then(({ data }) => data)
export const sendMessage = (id, text, signal) =>
  api.post(thread(id) + 'messages/', { text }, { signal }).then(({ data }) => data)
export const readConversation = (id, messageId, signal) =>
  api.post(thread(id) + 'read/', { message_id: messageId }, { signal })
export const readNotification = (id, signal) => api.post(alerts + encodeURIComponent(id) + '/read/', null, { signal })
export const readAllNotifications = (signal) => api.post(alerts + 'read-all/', null, { signal })

export function communicationError(error, fallback) {
  const { status, data } = error.response || {}
  if (status === 404) return 'This record is unavailable.'
  if (status === 401) return 'Your session expired. Sign in to continue.'
  if (status === 429) return 'You’re sending messages too quickly. Try again in a moment.'
  return data?.text?.[0] || (typeof data?.detail === 'string' ? data.detail : fallback)
}
