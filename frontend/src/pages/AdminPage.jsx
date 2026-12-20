import { useState } from 'react'
import { Activity, Briefcase, Building2, ClipboardList, Flag, FolderOpen, Handshake, LayoutDashboard, Megaphone, MessageSquareText, Star, UsersRound } from 'lucide-react'
import { Navigate, NavLink, useNavigate, useParams, useSearchParams } from 'react-router'
import { FormField } from '../components/FormFields'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { EmptyState } from '../components/PageStatus'
import { ReasonDialog } from '../components/ReasonDialog'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { api } from '../services/api'
import { StaffRecords } from './StaffPage'

const sections = {
  overview: ['Overview', LayoutDashboard, 'stats'],
  users: ['Users', UsersRound, 'accounts'],
  companies: ['Companies', Building2, 'content', 'company'],
  jobs: ['Jobs', Briefcase, 'content', 'job'],
  projects: ['Freelance projects', FolderOpen, 'content', 'project'],
  applications: ['Applications', ClipboardList, 'history', 'applications'],
  proposals: ['Proposals', MessageSquareText, 'history', 'proposals'],
  contracts: ['Contracts', Handshake, 'history', 'contracts'],
  reviews: ['Reviews', Star, 'content', 'review'],
  reports: ['Reports', Flag, 'reports'],
  announcements: ['Announcements', Megaphone, 'announcements'],
  audit: ['Activity log', Activity, 'audit'],
}
const capabilities = {
  account_status: true, verify_company: true, resolve_reports: true, message_evidence: true,
  moderate: { company: true, job: true, project: true, review: true },
}

function Announcements({ userId }) {
  const [params, setParams] = useSearchParams()
  const request = useApiRequest('admin/platform/announcements/?' + params, userId)
  const [editing, setEditing] = useState(null)
  const [action, setAction] = useState(null)
  const [notice, setNotice] = useState('')

  function confirm(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const values = { title: data.get('title').trim(), body: data.get('body').trim(), is_published: data.has('published') }
    publish(values, editing)
  }

  function publish(values, { id, updated_at }) {
    setAction({
      password: true,
      title: values.is_published ? 'Publish announcement' : 'Save unpublished announcement',
      confirm: values.is_published ? 'Publish' : 'Save unpublished',
      submit: (reason, signal, confirmation, credentials) => api.request({
        url: 'admin/platform/announcements/' + (id ? id + '/' : ''),
        method: id ? 'patch' : 'post', data: { ...values, reason, ...credentials, expected_update: updated_at }, signal,
      }),
    })
  }

  function updateFilter(name, value) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  return (
    <>
      <div className="staff-filters">
        <form key={params.get('search')} onSubmit={(event) => {
          event.preventDefault()
          updateFilter('search', new FormData(event.currentTarget).get('search').trim())
        }}>
          <label>Search <input name="search" type="search" maxLength={150} defaultValue={params.get('search') || ''} /></label>
          <button type="submit" className="button secondary">Search</button>
        </form>
        <label>Publication <select value={params.get('published') || ''} onChange={(event) => updateFilter('published', event.target.value)}>
          <option value="">All</option><option value="true">Published</option><option value="false">Unpublished</option>
        </select></label>
        <button className="button primary" type="button" onClick={() => setEditing({})}>New announcement</button>
      </div>
      {notice && <p className="form-notice" role="status">{notice}</p>}
      {editing && <form key={editing.id || 'new'} className="listing account-form platform-announcement" onSubmit={confirm}>
        <h2>{editing.id ? 'Edit announcement' : 'New announcement'}</h2>
        <FormField name="announcement-title" label="Title">
          <input id="announcement-title" name="title" defaultValue={editing.title} maxLength={150} required />
        </FormField>
        <FormField name="announcement-body" label="Message">
          <textarea id="announcement-body" name="body" defaultValue={editing.body} maxLength={2000} required />
        </FormField>
        <label><input name="published" type="checkbox" defaultChecked={editing.is_published} /> Show on the homepage</label>
        <div className="form-actions">
          <button type="submit" className="button primary">Continue</button>
          <button type="button" className="button secondary" onClick={() => setEditing(null)}>Cancel</button>
        </div>
      </form>}
      <JobRequestStatus request={request} subject="announcements" />
      {request.data && <p className="platform-count">{request.data.count} {request.data.count === 1 ? 'announcement' : 'announcements'}</p>}
      {request.data?.count === 0 && <EmptyState title="No announcements in this view" />}
      <div className="project-entries">
        {request.data?.results.map((item) => <article className="listing staff-card" key={item.id}>
          <div className="workspace-heading"><h2>{item.title}</h2><span className="job-badge" data-status={item.is_published ? 'PUBLISHED' : 'DRAFT'}>{item.is_published ? 'Published' : 'Unpublished'}</span></div>
          <p className="job-prose">{item.body}</p>
          <div className="job-actions">
            <button className="button secondary" type="button" onClick={() => setEditing(item)}>Edit</button>
            <button className="button secondary" type="button" onClick={() => publish({
              title: item.title, body: item.body, is_published: !item.is_published,
            }, item)}>{item.is_published ? 'Unpublish' : 'Publish'}</button>
          </div>
        </article>)}
      </div>
      {request.data && <JobPagination data={request.data} params={params} setParams={setParams} />}
      {action && <ReasonDialog action={action} onCancel={() => setAction(null)} onSuccess={() => {
        setNotice('Announcement saved.')
        setEditing(null)
        setAction(null)
        if (params.has('page')) {
          const next = new URLSearchParams(params)
          next.delete('page')
          setParams(next)
        }
        request.retry()
      }} />}
    </>
  )
}

export function AdminPage() {
  const { user } = useAuth()
  const { section = 'overview' } = useParams()
  const navigate = useNavigate()
  if (!Object.hasOwn(sections, section)) return <Navigate to="/admin" replace />
  const [title, , tab, recordKind] = sections[section]
  return (
    <div className="shell interior platform-layout">
      <aside className="platform-sidebar listing">
        <p>Platform management</p>
        <nav aria-label="Platform administration">
          {Object.entries(sections).map(([key, [label, Icon]]) => (
            <NavLink key={key} to={key === 'overview' ? '/admin' : '/admin/' + key} end>
              <Icon size={17} aria-hidden="true" />{label}
            </NavLink>
          ))}
        </nav>
        <div className="platform-mobile-nav">
          <FormField name="platform-section" label="Jump to section">
            <select id="platform-section" value={section} onChange={(event) => {
              const next = event.target.value
              navigate(next === 'overview' ? '/admin' : '/admin/' + next)
            }}>
              {Object.entries(sections).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </FormField>
        </div>
        <a href="/django-admin/">Django administration</a>
      </aside>
      <section className="platform-main" aria-labelledby="platform-title">
        <div className="workspace-heading"><div>
          <p className="eyebrow">Owner portal</p>
          <h1 id="platform-title">{title}</h1>
        </div></div>
        {tab === 'announcements'
          ? <Announcements userId={user.id} />
          : <StaffRecords key={section} tab={tab} recordKind={recordKind} userId={user.id} capabilities={capabilities} platform />}
      </section>
    </div>
  )
}
