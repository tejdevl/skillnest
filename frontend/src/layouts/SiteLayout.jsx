import { useState } from 'react'
import { Layers } from 'lucide-react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { useAuth } from '../context/AuthContext'

export function SiteLayout() {
  const { user, loading, logout } = useAuth()
  const navigate = useNavigate()
  const [signingOut, setSigningOut] = useState(false)
  const [logoutError, setLogoutError] = useState(false)

  async function handleLogout() {
    setSigningOut(true)
    setLogoutError(false)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setLogoutError(true)
    } finally {
      setSigningOut(false)
    }
  }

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
            {user && <NavLink to="/dashboard">Dashboard</NavLink>}
          </nav>
          <div className="header-actions">
            {user ? (
              <>
                <NavLink to="/profile">Profile</NavLink>
                <button className="button secondary" type="button" onClick={handleLogout} disabled={signingOut}>
                  {signingOut ? 'Logging out…' : 'Log out'}
                </button>
              </>
            ) : !loading && (
              <>
                <NavLink to="/login">Log in</NavLink>
                <Link className="button primary" to="/register">Sign up</Link>
              </>
            )}
          </div>
        </div>
      </header>
      {logoutError && user && <p className="shell form-error logout-error" role="alert">We couldn’t log you out. Please try again.</p>}
      <main id="main" tabIndex={-1}><Outlet /></main>
      <footer><div className="shell footer-inner"><strong>SkillNest</strong><span>Jobs and freelance projects</span></div></footer>
    </>
  )
}
