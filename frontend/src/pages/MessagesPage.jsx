import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, MessageSquare, Send } from 'lucide-react'
import { Link, NavLink, useParams, useSearchParams } from 'react-router'
import { CommunicationStatus, CommunicationTime, UnreadBadge } from '../components/CommunicationStatus'
import { JobPagination } from '../components/JobDisplay'
import { EmptyState } from '../components/PageStatus'
import { ReportButton } from '../components/ReportButton'
import { UserAvatar } from '../components/UserAvatar'
import { useCommunication } from '../context/CommunicationContext'
import { useAuth } from '../context/AuthContext'
import { usePolledRequest } from '../hooks/useVisiblePolling'
import {
  communicationError, conversationDetails, listConversations, listMessages, readConversation, sendMessage,
} from '../services/communication'

function cursorFrom(page) {
  return page.next ? new URL(page.next).searchParams.get('cursor') : null
}

function mergeMessages(current, incoming) {
  const unique = new Map([...current, ...incoming].map((message) => [message.id, message]))
  return [...unique.values()].sort((a, b) => a.id - b.id)
}

function ConversationList({ page, params, setParams, request }) {
  return (
    <aside className="listing inbox-list" aria-labelledby="inbox-title">
      <h2 id="inbox-title">Inbox</h2>
      <CommunicationStatus request={request} subject="your inbox" />
      {request.data?.count === 0 && (
        <EmptyState icon={MessageSquare} title="Your inbox is empty">
          Open an application, proposal, or contract to start a conversation.
        </EmptyState>
      )}
      <ul className="channel-list">
        {request.data?.results.map((conversation) => (
          <li key={conversation.id}>
            <NavLink to={'/messages/' + conversation.id + (page > 1 ? '?page=' + page : '')}>
              <span className="channel-heading">
                <span className="conversation-person">
                  <UserAvatar id={conversation.participant_id} name={conversation.participant_name}
                    version={conversation.participant_avatar_version} />
                  <strong>{conversation.participant_name}</strong>
                </span>
                <UnreadBadge count={conversation.unread_count} />
              </span>
              <span>{conversation.context.title}</span>
              <small className="message-preview">{conversation.last_message?.text || 'No messages yet'}</small>
              <CommunicationTime value={conversation.updated_at} label="Updated" />
            </NavLink>
          </li>
        ))}
      </ul>
      {request.data && <JobPagination data={request.data} params={params} setParams={setParams} />}
    </aside>
  )
}

function MessageHistory({ messages, userId, cursor, loadOlder, loading }) {
  const historyRef = useRef(null)
  const previous = useRef(null)

  useLayoutEffect(() => {
    const panel = historyRef.current
    const first = messages[0]?.id
    const last = messages.at(-1)?.id
    const before = previous.current
    if (!before || (before.bottom && before.last !== last)) {
      panel.scrollTop = panel.scrollHeight
    } else if (before.first !== first && before.last === last) {
      panel.scrollTop = before.top + panel.scrollHeight - before.height
    }
    previous.current = {
      first, last, height: panel.scrollHeight, top: panel.scrollTop,
      bottom: panel.scrollHeight - panel.clientHeight - panel.scrollTop < 28,
    }
  }, [messages])

  function trackScroll() {
    const panel = historyRef.current
    previous.current.top = panel.scrollTop
    previous.current.bottom = panel.scrollHeight - panel.clientHeight - panel.scrollTop < 28
  }

  return (
    <div className="message-history" ref={historyRef} onScroll={trackScroll} tabIndex={0} aria-label="Message history">
      {cursor && <button className="button secondary" type="button" onClick={loadOlder} disabled={loading}>
        {loading ? 'Loading…' : 'Load earlier messages'}
      </button>}
      {!messages.length && <p>No messages yet.</p>}
      <ol className="message-bubbles" role="log" aria-label="Conversation messages">
        {messages.map((message) => {
          const own = message.sender_id === userId
          return (
            <li key={message.id} className={own ? 'is-own' : undefined}>
              <span className="sr-only">{own ? 'You' : 'Participant'}</span>
              <p>{message.text}</p>
              <CommunicationTime value={message.created_at} label="Sent" />
              {!own && <ReportButton type="message" id={message.id} compact />}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

function Chat({ id, userId, refreshInbox, page }) {
  const { refreshMessages, refreshNotifications } = useCommunication()
  const [history, setHistory] = useState({ messages: [], cursor: null })
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [readingOlder, setReadingOlder] = useState(false)
  const [sending, setSending] = useState(false)
  const olderRequest = useRef(null)
  const sendRequest = useRef(null)
  const request = usePolledRequest(id, async (signal) => {
    const responses = await Promise.allSettled([
      conversationDetails(id, signal), listMessages(id, undefined, signal),
    ])
    const [conversation, latest] = responses.map((response) => {
      if (response.status === 'rejected') throw response.reason
      return response.value
    })
    return { conversation, latest }
  }, async ({ conversation, latest }, signal) => {
    setHistory((previous) => {
      const latestIds = new Set(latest.results.map((message) => message.id))
      const overlaps = previous.messages.some((message) => latestIds.has(message.id))
      return overlaps
        ? { ...previous, messages: mergeMessages(previous.messages, latest.results) }
        : { messages: mergeMessages([], latest.results), cursor: cursorFrom(latest) }
    })
    const last = latest.results[0]
    if (conversation.unread_count && last && !document.hidden) {
      await readConversation(id, last.id, signal)
      if (!signal.aborted) {
        refreshMessages()
        refreshInbox()
      }
    }
  })

  useEffect(() => () => {
    olderRequest.current?.abort()
    sendRequest.current?.abort()
  }, [])

  async function loadOlder() {
    if (!history.cursor || olderRequest.current) return
    const cursor = history.cursor
    const controller = new AbortController()
    olderRequest.current = controller
    setReadingOlder(true)
    setError('')
    try {
      const page = await listMessages(id, cursor, controller.signal)
      if (!controller.signal.aborted) {
        setHistory((previous) => previous.cursor === cursor
          ? { messages: mergeMessages(previous.messages, page.results), cursor: cursorFrom(page) } : previous)
      }
    } catch (error) {
      if (!controller.signal.aborted) setError(communicationError(error, 'We couldn’t load earlier messages.'))
    } finally {
      olderRequest.current = null
      if (!controller.signal.aborted) setReadingOlder(false)
    }
  }

  async function send(event) {
    event.preventDefault()
    if (!draft.trim() || sendRequest.current) return
    const controller = new AbortController()
    sendRequest.current = controller
    setSending(true)
    setError('')
    try {
      await sendMessage(id, draft, controller.signal)
      if (!controller.signal.aborted) {
        setDraft('')
        request.refresh()
        refreshInbox()
        refreshNotifications()
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setError(communicationError(error, 'We couldn’t send your message.'))
        if (error.response?.status === 409) request.refresh()
      }
    } finally {
      sendRequest.current = null
      if (!controller.signal.aborted) setSending(false)
    }
  }

  const conversation = request.data?.conversation
  return (
    <section className="listing chat-panel" aria-label="Current conversation">
      <Link className="company-back chat-back" to={page > 1 ? '/messages?page=' + page : '/messages'}>
        <ArrowLeft size={16} aria-hidden="true" /> Back to inbox
      </Link>
      <CommunicationStatus request={request} subject="the conversation" />
      {conversation && (
        <>
          <header className="chat-heading">
            <div className="conversation-person">
              <UserAvatar id={conversation.participant_id} name={conversation.participant_name}
                version={conversation.participant_avatar_version} />
              <div><h2>{conversation.participant_name}</h2><p>{conversation.context.title}</p></div>
            </div>
            {conversation.context.contract_id &&
              <Link to={'/dashboard/contracts/' + conversation.context.contract_id}>View contract</Link>}
          </header>
          <MessageHistory messages={history.messages} userId={userId} cursor={history.cursor}
            loadOlder={loadOlder} loading={readingOlder} />
          {error && <p className="form-error" role="alert">{error}</p>}
          {conversation.can_send ? (
            <form className="message-composer" onSubmit={send}>
              <label htmlFor="message-text" className="sr-only">Message</label>
              <textarea id="message-text" name="text" rows={2} value={draft} onChange={(event) => setDraft(event.target.value)}
                maxLength={2000} placeholder="Write a message…" disabled={sending} required />
              <button className="button primary" type="submit" disabled={sending || !draft.trim()}>
                <Send size={16} aria-hidden="true" /> {sending ? 'Sending…' : 'Send'}
              </button>
            </form>
          ) : <p className="chat-readonly">This conversation is read-only.</p>}
        </>
      )}
    </section>
  )
}

export function MessagesPage() {
  const { user } = useAuth()
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const page = params.get('page') || '1'
  const request = usePolledRequest(user.id + ':' + page, (signal) => listConversations(page, signal))

  return (
    <section className="shell interior communication-page">
      <div className="workspace-heading"><h1>Messages</h1></div>
      <div className={'messages-grid' + (id ? ' has-chat' : '')}>
        <ConversationList page={page} params={params} setParams={setParams} request={request} />
        {id ? <Chat key={user.id + ':' + id} id={id} userId={user.id} refreshInbox={request.refresh} page={page} /> :
          <div className="listing chat-placeholder"><MessageSquare size={28} aria-hidden="true" /><p>Select a conversation to read your messages.</p></div>}
      </div>
    </section>
  )
}
