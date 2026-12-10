import { Layers } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router'

export function SiteLayout() {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="site-header">
        <div className="shell header-inner">
          <Link className="brand" to="/"><span><Layers size={20} aria-hidden="true" /></span>SkillNest</Link>
          <nav aria-label="Main navigation">
            <NavLink to="/" end>Home</NavLink>
            <NavLink to="/jobs">Jobs</NavLink>
            <NavLink to="/projects">Projects</NavLink>
          </nav>
          <div className="header-actions">
            <NavLink to="/login">Log in</NavLink>
            <Link className="button primary" to="/register">Sign up</Link>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1}><Outlet /></main>
      <footer><div className="shell footer-inner"><strong>SkillNest</strong><span>Jobs and freelance projects</span></div></footer>
    </>
  )
}
