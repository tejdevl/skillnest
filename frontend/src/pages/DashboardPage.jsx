import { ArrowRight, Briefcase, FolderOpen, UserRound } from 'lucide-react'
import { Link } from 'react-router'
import { useAuth } from '../context/AuthContext'

function DashboardLink({ to, icon: Icon, title, detail }) {
  return (
    <Link className="dashboard-link" to={to}>
      <span className="skill-icon"><Icon size={20} aria-hidden="true" /></span>
      <span><strong>{title}</strong><small>{detail}</small></span>
      <ArrowRight size={18} aria-hidden="true" />
    </Link>
  )
}

export function DashboardPage() {
  const { user } = useAuth()
  const recruiter = user.role === 'RECRUITER'

  return (
    <section className="shell interior account-workspace">
      <div className="workspace-heading">
        <h1>{recruiter ? 'Recruiter dashboard' : 'Member dashboard'}</h1>
        <p>{user.first_name ? `Welcome, ${user.first_name}.` : 'Welcome to SkillNest.'}</p>
      </div>
      <div className="dashboard-links">
        <DashboardLink to="/profile" icon={UserRound} title="Your profile"
          detail={recruiter ? 'Review your recruiting profile.' : 'Review your professional profile.'} />
        <DashboardLink to="/jobs" icon={Briefcase} title={recruiter ? 'Sample job listings' : 'Browse jobs'}
          detail={recruiter ? 'See how opportunities are presented to candidates.' : 'Explore sample roles that match your skills.'} />
        {!recruiter && <DashboardLink to="/projects" icon={FolderOpen} title="Browse projects"
          detail="Explore sample freelance opportunities." />}
      </div>
    </section>
  )
}
