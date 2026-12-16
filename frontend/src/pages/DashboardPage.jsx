import { ArrowRight, Bell, Bookmark, Briefcase, Building2, FileText, FolderOpen, Handshake, Plus, UserRound } from 'lucide-react'
import { Link, Navigate } from 'react-router'
import { useAuth } from '../context/AuthContext'
import { DashboardCounts } from '../components/DashboardCounts'
import { JobRequestStatus } from '../components/JobDisplay'
import { CommunicationTime } from '../components/CommunicationStatus'
import { notificationDestination } from '../components/NotificationFeed'
import { EmptyState } from '../components/PageStatus'
import { UserAvatar } from '../components/UserAvatar'
import { useApiRequest } from '../hooks/useApiRequest'
import { DashboardRecommendations } from './RecommendationsPage'

function DashboardLink({ to, icon: Icon, title, detail }) {
  return (
    <Link className="dashboard-link" to={to}>
      <span className="skill-icon"><Icon size={20} aria-hidden="true" /></span>
      <span><strong>{title}</strong>{detail && <small>{detail}</small>}</span>
      <ArrowRight size={18} aria-hidden="true" />
    </Link>
  )
}

function RecentActivity({ userId }) {
  const request = useApiRequest('notifications/', userId)
  return (
    <section className="dashboard-group dashboard-activity" aria-labelledby="recent-activity">
      <div className="section-heading"><h2 id="recent-activity">Recent activity</h2></div>
      <JobRequestStatus request={request} subject="recent activity" />
      {request.data?.count === 0 && (
        <EmptyState icon={Bell} title="No activity yet">Updates to your applications, projects and messages will appear here.</EmptyState>
      )}
      {request.data?.count > 0 && (
        <ul className="activity-list">
          {request.data.results.slice(0, 4).map((item) => (
            <li key={item.id}>
              <Link to={notificationDestination(item.subject) || '/notifications'}>
                <strong>{item.title}</strong>
                <span>{item.subject.title}</span>
                <CommunicationTime value={item.created_at} label="Received" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Link className="inline-action" to="/notifications">All notifications <ArrowRight size={16} aria-hidden="true" /></Link>
    </section>
  )
}

export function DashboardPage() {
  const { user } = useAuth()
  return user.is_superuser && user.is_staff ? <Navigate to="/admin" replace /> : <MarketplaceDashboard user={user} />
}

function MarketplaceDashboard({ user }) {
  const recruiter = user.role === 'RECRUITER'
  const request = useApiRequest(recruiter ? 'jobs/mine/counts/' : 'applications/mine/counts/', user.id)
  const projects = useApiRequest('projects/mine/counts/', user.id)
  const countLabels = recruiter
    ? [['open', 'Open jobs'], ['draft', 'Drafts'], ['archived', 'Archived jobs'], ['applications', 'Applications'], ['new_applications', 'New applications']]
    : [['total', 'Applications'], ['shortlisted', 'Shortlisted'], ['accepted', 'Accepted'], ['saved', 'Open saved jobs']]
  const projectLabels = [['projects', 'My projects'], ['open_projects', 'Open projects'],
    ...(!recruiter ? [['proposals', 'My proposals']] : []),
    ['active_contracts', 'Active contracts'], ['saved_projects', 'Saved open projects']]

  return (
    <section className="shell interior dashboard-area">
      <div className="dashboard-welcome">
        <UserAvatar id={user.id} name={`${user.first_name} ${user.last_name}`} version={user.avatar_version} />
        <div>
          <p className="eyebrow">{recruiter ? 'Recruiter dashboard' : 'Member dashboard'}</p>
          <h1>{user.first_name ? `Welcome, ${user.first_name}` : 'Welcome to SkillNest'}</h1>
        </div>
        <div className="job-actions">
          <Link className="button secondary" to="/profile"><UserRound size={17} aria-hidden="true" /> Your profile</Link>
          {recruiter ? <Link className="button primary" to="/dashboard/jobs/new"><Plus size={17} aria-hidden="true" /> Post a job</Link>
            : <Link className="button primary" to="/jobs">Find jobs <ArrowRight size={17} aria-hidden="true" /></Link>}
        </div>
      </div>
      <div className="dashboard-groups">
        <section className="dashboard-group" aria-labelledby="dashboard-jobs">
          <h2 id="dashboard-jobs">{recruiter ? 'Recruiting' : 'Job search'}</h2>
          <JobRequestStatus request={request} subject="job counts" />
          {request.data && <DashboardCounts data={request.data} labels={countLabels} />}
          <div className="dashboard-links">
            {recruiter ? (
              <>
                <DashboardLink to="/dashboard/jobs" icon={Briefcase} title="Manage jobs" detail="Publish roles and review applicants." />
                <DashboardLink to="/dashboard/companies" icon={Building2} title="Manage companies" detail="Register, edit, and archive companies." />
              </>
            ) : (
              <>
                <DashboardLink to="/dashboard/applications" icon={FileText} title="My applications" />
                <DashboardLink to="/dashboard/saved-jobs" icon={Bookmark} title="Saved jobs" />
              </>
            )}
            <DashboardLink to="/jobs" icon={Briefcase} title="Browse jobs" />
          </div>
        </section>
        <section className="dashboard-group" aria-labelledby="marketplace-dashboard">
          <h2 id="marketplace-dashboard">Freelancing</h2>
          <JobRequestStatus request={projects} subject="freelancing counts" />
          {projects.data && <DashboardCounts data={projects.data} labels={projectLabels} />}
          <div className="dashboard-links">
            <DashboardLink to="/dashboard/projects" icon={FolderOpen} title="My Freelance Projects" detail="Manage listings and review proposals." />
            <DashboardLink to="/dashboard/contracts?status=ACTIVE" icon={Handshake} title="My contracts" />
            {!recruiter && <DashboardLink to="/dashboard/proposals" icon={FileText} title="My proposals" />}
            <DashboardLink to="/dashboard/saved-projects" icon={Bookmark} title="Saved Freelance Projects" />
            <DashboardLink to="/projects" icon={FolderOpen} title="Browse freelance projects" />
          </div>
        </section>
        <RecentActivity userId={user.id} />
      </div>
      {!recruiter && <DashboardRecommendations />}
    </section>
  )
}
