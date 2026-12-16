import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { ActionMenu } from '../components/ActionMenu'
import { DashboardCounts } from '../components/DashboardCounts'
import { JobPagination, JobRequestStatus } from '../components/JobDisplay'
import { ReasonDialog } from '../components/ReasonDialog'
import { useAuth } from '../context/AuthContext'
import { useApiRequest } from '../hooks/useApiRequest'
import { api } from '../services/api'
import { displayDate } from '../utils/jobFields'

const sections = { stats: 'Overview', reports: 'Reports', accounts: 'Accounts', content: 'Content', audit: 'Audit log' }
const contentTypes = { company: 'Companies', job: 'Jobs', project: 'Projects', review: 'Reviews' }
const statuses = ['PENDING', 'RESOLVED', 'DISMISSED']
const auditLabels = {
  account_permissions: 'Account permissions changed',
  announcement_change: 'Announcement saved',
  project_deletion: 'Project deleted',
  account_status: 'Account status changed',
  company_verification: 'Company verification changed',
  company_availability: 'Company availability changed',
  content_visibility: 'Content visibility changed',
  report_resolution: 'Report resolved',
  message_evidence_access: 'Reported message accessed',
  listing_status: 'Listing status changed',
}

function Stats({ data }) {
  if (!Object.keys(data).length) return <p>You have no statistics permissions for individual models.</p>
  return (
    <div className="staff-summary-grid">
      {Object.entries(data).map(([name, values]) => (
        <article className="listing staff-card" key={name}>
          <h2 className="report-target">{name === 'projects' ? 'Freelance projects' : name}</h2>
          <DashboardCounts data={values} labels={Object.keys(values).map((key) => [key, key[0].toUpperCase() + key.slice(1)])} />
        </article>
      ))}
    </div>
  )
}

const historyStatuses = {
  applications: ['APPLIED', 'SHORTLISTED', 'ACCEPTED', 'REJECTED', 'WITHDRAWN'],
  proposals: ['SUBMITTED', 'SHORTLISTED', 'ACCEPTED', 'REJECTED'],
  contracts: ['ACTIVE', 'COMPLETED'],
}

export function StaffRecords({ tab, kinds = [], capabilities, userId, platform = false, recordKind }) {
  const [params, setParams] = useSearchParams()
  const [action, setAction] = useState(null)
  const [notice, setNotice] = useState('')
  const [evidence, setEvidence] = useState(null)
  const kind = recordKind || (kinds.includes(params.get('kind')) ? params.get('kind') : kinds[0])
  const listPath = ['content', 'history'].includes(tab) ? tab + '/' + kind : tab
  const base = platform ? 'admin/platform/' : 'admin/'
  const query = new URLSearchParams()
  for (const key of ['page', 'search', 'role', 'is_active', 'hidden', 'target_kind']) {
    if (params.has(key)) query.set(key, params.get(key))
  }
  const status = params.get('status') ?? (tab === 'reports' ? 'PENDING' : '')
  if (status && ['reports', 'history'].includes(tab)) query.set('status', status)
  const request = useApiRequest(base + listPath + '/?' + query, userId)

  function filter(key, value) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (key === 'kind') next.delete('search')
    if (value || key === 'status') next.set(key, value)
    else next.delete(key)
    setEvidence(null)
    setParams(next)
  }

  function decide(title, endpoint, values, options = {}) {
    setAction({
      title, confirm: options.confirm || title, description: options.description,
      reportId: options.reportId, evidenceOnly: options.evidenceOnly, confirmation: options.confirmation,
      submit: (reason, signal, confirmation) => api.request({
        url: base + endpoint, method: options.method || 'patch',
        data: { ...values, reason, ...(options.confirmation ? { title: confirmation } : {}) }, signal,
      }).then(({ data }) => data),
    })
  }

  function complete(result) {
    if (action.evidenceOnly) {
      setEvidence({ ...result, reportId: action.reportId })
    } else {
      setEvidence(null)
      setNotice(action.title + ' completed.')
      if ((result.mode === 'permanent' || (tab === 'reports' && status === 'PENDING'))
        && request.data.results.length === 1 && Number(query.get('page')) > 1) {
        const next = new URLSearchParams(params)
        next.set('page', String(Number(query.get('page')) - 1))
        setParams(next)
      } else {
        request.retry()
      }
    }
    setAction(null)
  }

  function accountCard(item) {
    const enable = !item.is_active
    return (
      <>
        <h2>{item.name || item.email}</h2>
        <p>{item.name && item.email + ' · '}#{item.id} · {item.is_superuser ? 'Superuser' : item.is_staff ? 'Staff' : item.role === 'RECRUITER' ? 'Recruiter' : 'Member'} · {item.is_active ? 'Active' : 'Suspended'}</p>
        {capabilities.account_status && (platform || !item.is_protected) && item.id !== userId &&
          <button className="button secondary" type="button" onClick={() => decide(
            enable ? 'Activate account' : 'Deactivate account', 'accounts/' + item.id + '/status/', { active: enable }, {
              description: enable ? 'The account holder can sign in again.' : 'Current sessions will be revoked.',
            })}>{enable ? 'Activate' : 'Deactivate'}</button>}
      </>
    )
  }

  function contentCard(item) {
    const lifecycle = platform && {
      company: { ACTIVE: 'archive', ARCHIVED: 'restore' },
      job: { PUBLISHED: 'close', DRAFT: 'archive', CLOSED: 'archive', ARCHIVED: 'restore' },
      project: { OPEN: 'cancel', DRAFT: 'archive', CANCELLED: 'archive', COMPLETED: 'archive', ARCHIVED: 'restore' },
    }[kind]?.[item.status]
    const label = lifecycle && lifecycle[0].toUpperCase() + lifecycle.slice(1) + ' ' + kind
    return (
      <>
        <div className="workspace-heading">
          <h2>{item.title}</h2>
          {item.hidden && <span className="job-badge">Hidden by moderation</span>}
        </div>
        <p>#{item.id}{item.status && ' · ' + item.status.toLowerCase()}{item.verified && ' · Verified'}</p>
        {item.rating && <p className="job-prose">{item.rating} out of 5 · {item.feedback}</p>}
        <div className="job-actions">
          {lifecycle && <button className="button secondary" type="button" onClick={() => decide(
            label, 'content/' + kind + '/' + item.id + '/lifecycle/', { action: lifecycle }, {
              method: 'post', description: 'This changes the listing status and records the reason in the activity log.',
            })}>{label}</button>}
          {item.status !== 'DELETED' && capabilities.moderate[kind] && <button className="button secondary" type="button" onClick={() => decide(
            item.hidden ? 'Restore visibility' : 'Hide content',
            'content/' + kind + '/' + item.id + '/visibility/', { hidden: !item.hidden }, {
              description: item.hidden ? 'Normal publishing rules will apply again.' : 'Existing related records will be kept.',
            })}>{item.hidden ? 'Restore visibility' : 'Hide content'}</button>}
          {platform && kind === 'project' && !item.hidden && !['DELETED', 'IN_PROGRESS'].includes(item.status) &&
            <button className="button danger-outline" type="button" onClick={() => decide(
              'Delete project safely', 'projects/' + item.id + '/delete/', {}, {
                description: 'The project will be removed from the marketplace. Existing protected history determines whether the record is retained.',
                method: 'post', confirmation: item.title,
              })}>Delete project</button>}
          {kind === 'company' && capabilities.verify_company &&
            <button className="button secondary" type="button" onClick={() => decide(
              item.verified ? 'Remove verification' : 'Verify company',
              'companies/' + item.id + '/verification/', { verified: !item.verified },
            )}>{item.verified ? 'Remove verification' : 'Verify company'}</button>}
        </div>
      </>
    )
  }

  function reportCard(item) {
    const deciding = item.status === 'PENDING' && capabilities.resolve_reports && userId !== item.reporter_id
    const message = item.target_type === 'message'
    const canReadEvidence = message && item.status === 'PENDING' && capabilities.message_evidence
    function decideReport(decision, label) {
      decide(label, 'reports/' + item.id + '/resolve/', { action: decision }, { method: 'post' })
    }
    return (
      <>
        <div className="workspace-heading">
          <h2>{item.subject}</h2><span className="job-badge">{item.status.toLowerCase()}</span>
        </div>
        <p>Report #{item.id} · {item.target_type} #{item.target_id} · Reporter #{item.reporter_id} · Reported {displayDate(item.created_at)}</p>
        <p className="job-prose">{item.reason}</p>
        {item.resolution_reason && <div><strong>Decision reason</strong><p className="job-prose">{item.resolution_reason}</p></div>}
        {evidence?.reportId === item.id && (
          <div className="staff-evidence">
            <h3>Reported message</h3><p className="job-prose">{evidence.text}</p>
            <button type="button" className="button secondary" onClick={() => setEvidence(null)}>Close evidence</button>
          </div>
        )}
        <div className="job-actions staff-record-actions">
          {canReadEvidence && evidence?.reportId !== item.id &&
            <button className="button secondary" type="button" onClick={() => decide(
              'View reported message', 'reports/' + item.id + '/evidence/', {}, {
                description: 'Access to this one reported message will be recorded in the audit log.',
                method: 'post', reportId: item.id, evidenceOnly: true,
              })}>View reported message</button>}
          {deciding && (
            <>
              <button className="button primary" type="button" onClick={() => decideReport('resolve', 'Resolve report')}>Resolve report</button>
              <ActionMenu label={item.subject}>
                <button type="button" onClick={() => decideReport('dismiss', 'Dismiss report')}>Dismiss report</button>
                {capabilities.moderate[item.target_type] &&
                  <button type="button" onClick={() => decideReport('hide', 'Hide and resolve')}>Hide and resolve</button>}
              </ActionMenu>
            </>
          )}
        </div>
      </>
    )
  }

  function auditCard(item) {
    return (
      <>
        <h2>{auditLabels[item.action] || item.action}</h2>
        <p>{item.target_kind} #{item.target_id} · Staff #{item.actor_id} · Recorded {displayDate(item.created_at)}</p>
        <p className="job-prose">{item.reason}</p>
        <details><summary>Recorded changes</summary>
          <pre>{JSON.stringify({ before: item.before, after: item.after }, null, 2)}</pre>
        </details>
      </>
    )
  }

  const renderRecord = { accounts: accountCard, content: contentCard, reports: reportCard, audit: auditCard,
    history: (item) => <>
      <div className="workspace-heading"><h2>{item.title}</h2><span className="job-badge">{item.status.toLowerCase()}</span></div>
      <p>Record #{item.id} · Member #{item.member_id} · Created {displayDate(item.created_at)}</p>
    </>,
  }[tab]

  function selectFilter(label, key, options, current = params.get(key) || '') {
    return <label>{label}<select value={current} onChange={(event) => filter(key, event.target.value)}>
      <option value="">All</option>
      {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
    </select></label>
  }

  return (
    <>
      {tab !== 'stats' && <div className="staff-filters">
        {tab === 'content' && !recordKind &&
          <label>Content type <select value={kind} onChange={(event) => filter('kind', event.target.value)}>
            {kinds.map((item) => <option key={item} value={item}>{contentTypes[item]}</option>)}
          </select></label>}
        {tab === 'reports' &&
          <label>Report status <select value={status} onChange={(event) => filter('status', event.target.value)}>
            <option value="">All reports</option>
            {statuses.map((item) => <option key={item} value={item}>{item.toLowerCase()}</option>)}
          </select></label>}
        {platform && tab === 'accounts' && selectFilter('Role', 'role', [['MEMBER', 'Member'], ['RECRUITER', 'Recruiter']])}
        {platform && tab === 'accounts' && selectFilter('Account status', 'is_active', [['true', 'Active'], ['false', 'Suspended']])}
        {platform && tab === 'content' && selectFilter('Visibility', 'hidden', [['false', 'Not hidden'], ['true', 'Hidden']])}
        {platform && tab === 'audit' && selectFilter('Record type', 'target_kind',
          ['user', 'company', 'job', 'project', 'review', 'report', 'announcement'].map((value) => [value, value]))}
        {tab === 'history' && selectFilter('Status', 'status', historyStatuses[kind].map((value) => [value, value.toLowerCase()]), status)}
        <form key={kind + ':' + (params.get('search') || '')} onSubmit={(event) => {
          event.preventDefault()
          filter('search', new FormData(event.currentTarget).get('search').trim())
        }}>
          <label>Search <input name="search" type="search" maxLength={150} defaultValue={params.get('search') || ''} /></label>
          <button className="button secondary" type="submit">Search</button>
        </form>
      </div>}
      {notice && <p className="form-notice" role="status">{notice}</p>}
      <JobRequestStatus request={request} subject={tab === 'history' ? kind : sections[tab].toLowerCase()} />
      {tab === 'stats' && request.data && <Stats data={request.data} />}
      {request.data?.count === 0 && <p>No records match this view.</p>}
      {request.data?.results?.length > 0 && (
        <div className="project-entries">
          {request.data.results.map((item) => <article className="listing staff-card" key={item.id}>{renderRecord(item)}</article>)}
        </div>
      )}
      {request.data?.results && <JobPagination data={request.data} params={params} setParams={setParams} />}
      {action && <ReasonDialog action={action} onCancel={() => setAction(null)} onSuccess={complete} />}
    </>
  )
}

export function StaffPage() {
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const request = useApiRequest('admin/capabilities/', user.id)
  const capabilities = request.data
  const kinds = Object.keys(contentTypes).filter((kind) => capabilities?.content[kind])
  const tabs = Object.keys(sections).filter((name) => name === 'content' ? kinds.length : capabilities?.[name])
  const tab = tabs.includes(params.get('tab')) ? params.get('tab') : tabs[0]
  return (
    <section className="shell interior staff-area">
      <div className="workspace-heading">
        <h1>Staff dashboard</h1>
        <p>Review marketplace activity, moderation cases and the audit log.</p>
      </div>
      <JobRequestStatus request={request} subject="staff permissions" />
      {capabilities && !tab && <p>Your account has no staff dashboard permissions.</p>}
      {tab && (
        <>
          <nav className="staff-nav" aria-label="Staff sections">
            {tabs.map((item) => <button key={item} type="button" className={'button ' + (tab === item ? 'primary' : 'secondary')}
              aria-pressed={tab === item} onClick={() => setParams({ tab: item })}>{sections[item]}</button>)}
          </nav>
          <StaffRecords key={user.id + ':' + tab} tab={tab} kinds={kinds} capabilities={capabilities} userId={user.id} />
        </>
      )}
    </section>
  )
}
