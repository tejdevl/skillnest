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
  account_credentials: 'Account credentials changed',
  account_deletion: 'Account deleted',
  account_unretired: 'Account unretired',
  job_release: 'Job archive released',
  project_release: 'Project cancellation released',
  account_retired: 'Account retired',
  job_deletion: 'Job deleted',
  company_deletion: 'Company deleted',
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

const lifecycleStatuses = {
  company: ['ACTIVE', 'ARCHIVED'],
  job: ['DRAFT', 'PUBLISHED', 'CLOSED', 'ARCHIVED'],
  project: ['DRAFT', 'OPEN', 'IN_PROGRESS', 'CANCELLED', 'COMPLETED', 'ARCHIVED', 'DELETED'],
}

function Status({ value }) {
  return <span className="job-badge" data-status={value}>{value.replaceAll('_', ' ').toLowerCase()}</span>
}

function Fields({ data }) {
  return <dl className="platform-fields">
    {Object.entries(data).filter(([, value]) => value != null && value !== '').map(([key, value]) =>
      <div key={key}><dt>{key}</dt><dd>{['Updated', 'Joined', 'Completed'].includes(key) ? displayDate(value) : value}</dd></div>)}
  </dl>
}

function AccountProfile({ id, userId }) {
  const request = useApiRequest('admin/platform/accounts/' + id + '/profile/', userId)
  return <>
    <JobRequestStatus request={request} subject="profile" />
    {request.data && <Fields data={request.data} />}
  </>
}

export function StaffRecords({ tab, kinds = [], capabilities, userId, platform = false, recordKind }) {
  const [params, setParams] = useSearchParams()
  const [profile, setProfile] = useState(null)
  const [action, setAction] = useState(null)
  const [notice, setNotice] = useState('')
  const [evidence, setEvidence] = useState(null)
  const kind = recordKind || (kinds.includes(params.get('kind')) ? params.get('kind') : kinds[0])
  const listPath = ['content', 'history'].includes(tab) ? tab + '/' + kind : tab
  const base = platform ? 'admin/platform/' : 'admin/'
  const query = new URLSearchParams()
  for (const key of ['page', 'search', 'role', 'is_active', 'hidden', 'verified', 'target_kind', 'rating', 'actor_id', 'action', 'start', 'end']) {
    if (params.has(key)) query.set(key, params.get(key))
  }
  if (tab === 'accounts') {
    if (params.get('is_active') === 'retired') {
      query.delete('is_active')
      query.set('retired', 'true')
    } else if (params.get('is_active') === 'false') query.set('retired', 'false')
  }
  const status = params.get('status') ?? (tab === 'reports' ? 'PENDING' : '')
  if (status && ['reports', 'history', 'content'].includes(tab)) query.set('status', status)
  const request = useApiRequest(base + listPath + '/?' + query, userId)

  const metric = tab === 'accounts' ? 'users' : tab === 'content' ? (kind === 'company' ? 'companies' : kind + 's') : tab
  const summary = useApiRequest(platform && ['accounts', 'content', 'reports'].includes(tab) ? base + 'stats/' : null, userId)
  const totals = summary.data?.[metric]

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
      password: platform, deadline: options.deadline, job: kind === 'job', unretire: values.action === 'unretire',
      danger: options.danger ?? Boolean(options.confirmation),
      submit: (reason, signal, confirmation, credentials) => api.request({
        url: base + endpoint, method: options.method || 'patch',
        data: { ...values, reason, ...credentials, ...(options.confirmation ? { [options.field || "title"]: confirmation } : {}) }, signal,
      }).then(({ data }) => data),
    })
  }

  function complete(result) {
    if (action.evidenceOnly) {
      setEvidence({ ...result, reportId: action.reportId })
    } else {
      setEvidence(null)
      summary.retry()
      setNotice(action.title + ' completed.')
      if ((result.mode === 'permanent' || status || query.has('hidden') || query.has('verified') || query.has('is_active') || query.has('retired'))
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
    const other = item.id !== userId && !item.retired
    const manage = (action, label, description, exact = false) => decide(label, 'accounts/' + item.id + '/manage/',
      { action }, { method: 'post', field: 'email', confirmation: exact ? item.email : undefined,
        danger: !['promote', 'unretire'].includes(action), description: item.email + ' — ' + description })
    return (
      <>
        <h2>{item.name || item.email}</h2>
        <p>{item.name && item.email + ' · '}#{item.id} · {item.is_superuser ? 'Superuser' : item.is_staff ? 'Staff' : item.role === 'RECRUITER' ? 'Recruiter' : 'Member'} · <Status value={item.retired ? 'RETIRED' : item.is_active ? 'ACTIVE' : 'SUSPENDED'} /></p>
        <div className="job-actions">
        {platform && <button type="button" className="button secondary" aria-expanded={profile === item.id}
          onClick={() => setProfile(profile === item.id ? null : item.id)}>{profile === item.id ? 'Close profile' : 'View Profile'}</button>}
        {platform && item.retired && !item.is_active && !item.is_protected && item.id !== userId &&
          <button type="button" className="button primary" onClick={() => manage('unretire', 'Unretire Account',
            'Set a new password and share it privately with the verified account holder. Previous sessions stay revoked.', true)}>Unretire Account</button>}
        {platform && other && (item.is_superuser || item.can_promote) &&
          <button type="button" className={'button ' + (item.is_superuser ? 'danger-outline' : 'primary')}
            onClick={() => item.is_superuser
              ? manage('revoke', 'Revoke Superadmin', 'Remove staff and owner access. The marketplace role stays unchanged.')
              : manage('promote', 'Make Superadmin', 'Grant full platform and Django administration access. Existing sessions will end.')}>
            {item.is_superuser ? 'Revoke Superadmin' : 'Make Superadmin'}
          </button>}
        {capabilities.account_status && (platform || !item.is_protected) && other &&
          <button className={'button ' + (enable ? 'secondary' : 'danger-outline')} type="button" onClick={() => decide(
            enable ? 'Activate account' : 'Deactivate account', 'accounts/' + item.id + '/status/', { active: enable }, {
              danger: !enable, description: enable ? 'The account holder can sign in again.' : 'Current sessions will be revoked.',
            })}>{enable ? 'Activate' : 'Deactivate'}</button>}
        {platform && item.id !== userId && !item.is_protected && <>
          {!item.retired && <button type="button" className="button danger-outline" onClick={() => manage('retire', 'Retire account',
            'Retirement discards the current password and revokes all sessions. Related records remain. Restoring access requires a new password.', true)}>Retire account</button>}
          <button type="button" className="button danger-outline" onClick={() => manage('delete', 'Delete Permanently',
            'Remove this account and profile irreversibly. If protected history exists, use Retire account instead.', true)}>Delete Permanently</button>
        </>}
        </div>
        {platform && profile === item.id && <AccountProfile id={item.id} userId={userId} />}
      </>
    )
  }

  function contentCard(item) {
    const lifecycle = platform && {
      company: { ACTIVE: 'archive', ARCHIVED: 'restore' },
      job: { PUBLISHED: 'close', DRAFT: 'archive', CLOSED: 'archive', ARCHIVED: 'restore' },
      project: { OPEN: 'cancel', DRAFT: 'archive', CANCELLED: 'archive', COMPLETED: 'archive', ARCHIVED: 'restore' },
    }[kind]?.[item.status]
    const noun = kind[0].toUpperCase() + kind.slice(1)
    const label = lifecycle && lifecycle[0].toUpperCase() + lifecycle.slice(1) + ' ' + noun
    const endpoint = 'content/' + kind + '/' + item.id + '/'
    const blockers = Object.entries(item.dependencies || {}).filter(([, count]) => count)
      .map(([name, count]) => count === true ? 'linked reports' : count + ' ' + (count === 1 ? name.slice(0, -1) : name)).join(', ')
    const restriction = blockers ? 'Protected records include ' + blockers + '.'
      : item.hidden ? 'Resolve the moderation hold before deleting.' : ''
    function removeListing() {
      const title = 'Delete ' + noun
      if (item.can_delete || item.deletion?.mode) {
        const soft = item.deletion?.mode === 'soft'
        decide(title, kind === 'project' ? 'projects/' + item.id + '/delete/' : endpoint + 'delete/', {}, {
          method: 'post', confirmation: item.title, confirm: soft ? title : 'Delete permanently',
          description: soft
            ? 'This removes the project from discovery and management. Protected history stays available. You cannot undo this action.'
            : 'This permanently deletes the ' + kind + ' and cannot be undone.',
        })
      } else if (kind === 'company' && item.status === 'ACTIVE') {
        decide('Archive Company', endpoint + 'lifecycle/', { action: 'archive' }, {
          method: 'post', danger: true, confirm: 'Archive instead',
          description: item.title + ' must be archived before permanent deletion. ' + restriction +
            ' Archiving hides the company and its jobs while preserving all history.',
        })
      } else {
        const guidance = kind === 'job' && item.status !== 'ARCHIVED'
          ? 'Close published jobs and archive them before deletion.' : 'Related records or moderation prevent deletion.'
        setAction({ title, info: true, description: item.deletion?.reason || restriction || guidance })
      }
    }
    return (
      <>
        <div className="workspace-heading">
          <h2>{item.title}</h2>
          {item.hidden && <span className="job-badge">Hidden by moderation</span>}
        </div>
        <p>#{item.id} {item.status && <Status value={item.status} />} {kind === 'company' && <Status value={item.verified ? 'VERIFIED' : 'UNVERIFIED'} />}</p>
        {item.rating && <p>Reviewer · {item.reviewer || 'User'} #{item.reviewer_id} · Recipient #{item.recipient_id} · Contract #{item.contract_id}</p>}
        {platform && item.deletion?.reason && item.status !== 'DELETED' && <p>{item.deletion.reason}</p>}
        {platform && restriction && item.dependencies && <p>{restriction}</p>}
        {platform && item.deadline && <p>{kind === 'job' ? 'Application' : 'Proposal'} deadline · {displayDate(item.deadline)}</p>}
        {item.rating && <p className="job-prose">{item.rating} out of 5 · {item.feedback}</p>}
        <div className="job-actions">
          {lifecycle && !(lifecycle === 'restore' && item.can_restore === false) && <button className="button secondary" type="button" onClick={() => decide(
            label, 'content/' + kind + '/' + item.id + '/lifecycle/', { action: lifecycle }, {
              method: 'post', danger: ['cancel', 'archive', 'close'].includes(lifecycle),
              description: item.title + ' — ' + (lifecycle === 'cancel'
                ? 'Cancellation rejects pending bids. Reopening requires a separate moderation release.'
                : 'This changes the listing status and records the reason in the activity log.'),
            })}>{label}</button>}
          {item.status !== 'DELETED' && capabilities.moderate[kind] && <button className="button secondary" type="button" onClick={() => decide(
            item.hidden ? 'Restore visibility' : 'Hide content',
            'content/' + kind + '/' + item.id + '/visibility/', { hidden: !item.hidden }, {
              description: item.hidden ? 'Normal publishing rules will apply again.' : 'Existing related records will be kept.',
            })}>{item.hidden ? 'Restore visibility' : 'Hide content'}</button>}
          {platform && item.can_release && <button type="button" className="button secondary" onClick={() => decide(
            'Release staff cancellation', endpoint + 'lifecycle/', { action: 'release' }, {
              method: 'post', confirmation: item.title, danger: false,
              description: 'The project will stay cancelled. The owner can then reopen it or remove it with history retained.',
            })}>Release staff cancellation</button>}
          {platform && item.can_reopen && <button type="button" className="button primary" onClick={() => decide(
            'Reopen ' + noun, endpoint + 'lifecycle/', { action: 'reopen' }, {
              method: 'post', deadline: item.deadline, description: 'Reopen ' + item.title +
                (kind === 'job' ? ' for applications. Existing submissions stay on file.' : ' to new proposals. Previous bids stay on file.'),
            })}>Reopen {noun}</button>}
          {platform && kind !== 'review' && item.status !== 'DELETED' &&
            <button className="button danger-outline" type="button" onClick={removeListing}>Delete {noun}</button>}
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
          <h2>{item.subject}</h2><Status value={item.status} />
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
      <div className="workspace-heading"><h2>{item.title}</h2><Status value={item.status} /></div>
      <p>Record #{item.id} · Member #{item.member_id} · Created {displayDate(item.created_at)}</p>
      <details><summary>View details</summary><Fields data={item.details} /></details>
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
      {totals && <div className="platform-totals" aria-label="Platform totals">
        <DashboardCounts data={totals} labels={Object.keys(totals).map(key => [key, key[0].toUpperCase() + key.slice(1)])} />
      </div>}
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
        {platform && tab === 'accounts' && selectFilter('Account status', 'is_active', [['true', 'Active'], ['false', 'Suspended'], ['retired', 'Retired']])}
        {platform && tab === 'content' && selectFilter('Visibility', 'hidden', [['false', 'Not hidden'], ['true', 'Hidden']])}
        {platform && tab === 'content' && lifecycleStatuses[kind] && selectFilter('Status', 'status',
          lifecycleStatuses[kind].map(value => [value, value.replaceAll('_', ' ').toLowerCase()]))}
        {platform && kind === 'company' && selectFilter('Verification', 'verified', [['true', 'Verified'], ['false', 'Unverified']])}
        {platform && kind === 'review' && selectFilter('Rating', 'rating', [5, 4, 3, 2, 1].map(value => [value, value + ' / 5']))}
        {platform && tab === 'reports' && selectFilter('Reported type', 'target_kind',
          [...Object.keys(contentTypes), 'message'].map(value => [value, value]))}
        {platform && tab === 'audit' && <>
          {selectFilter('Action', 'action', Object.entries(auditLabels))}
          <label>Administrator ID<input type="number" min="1" value={params.get('actor_id') || ''}
            onChange={event => filter('actor_id', event.target.value)} /></label>
          {['start', 'end'].map(key => <label key={key}>{key === 'start' ? 'From' : 'Through'}
            <input type="date" value={params.get(key) || ''} onChange={event => filter(key, event.target.value)} /></label>)}
        </>}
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
      {platform && request.data?.results && <p className="platform-count" role="status">{request.data.count} {request.data.count === 1 ? 'result' : 'results'}</p>}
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
