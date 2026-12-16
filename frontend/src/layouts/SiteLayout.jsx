import { useEffect, useRef, useState } from 'react'
import { Layers, LogOut, Menu, UserRound, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useAuth } from '../context/AuthContext'
import { UserAvatar } from '../components/UserAvatar'
import { ActionMenu } from '../components/ActionMenu'
import { CommunicationNav } from '../components/CommunicationNav'
import { usePointerReflection } from '../hooks/usePointerReflection'

export function SiteLayout() {
  const { user, loading, logout } = useAuth()
  const platformOwner = user?.is_staff && user.is_superuser
  const navigate = useNavigate()
  const location = useLocation()
  usePointerReflection(location.pathname)
  const [menuLocation, setMenuLocation] = useState(null)
  const menuButton = useRef(null)
  const menu = useRef(null)
  const menuOpen = menuLocation === location
  useEffect(() => {
    if (menuOpen) menu.current?.querySelector('a')?.focus()
  }, [menuOpen])
  const [signingOutFrom, setSigningOutFrom] = useState(null)
  const signingOut = signingOutFrom === location
  const [logoutError, setLogoutError] = useState(false)

  async function handleLogout() {
    setSigningOutFrom(location)
    setLogoutError(false)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setLogoutError(true)
      setSigningOutFrom(null)
    }
  }

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="site-header" onKeyDown={(event) => {
        if (event.defaultPrevented || !menuOpen || event.key !== 'Escape') return
        setMenuLocation(null)
        menuButton.current?.focus()
      }}>
        <div className="shell header-inner">
          <Link className="brand" to="/"><span><Layers size={20} aria-hidden="true" /></span>SkillNest</Link>
          <nav ref={menu} id="main-navigation" className={menuOpen ? 'main-nav is-open' : 'main-nav'} aria-label="Main navigation"
            onClick={(event) => { if (event.target.closest('a')) setMenuLocation(null) }}>
            <NavLink to="/" end>Home</NavLink>
            <NavLink to="/jobs">Jobs</NavLink>
            <NavLink to="/projects">Freelancing</NavLink>
            <NavLink to="/companies">Companies</NavLink>
            {user && !platformOwner && <NavLink to="/dashboard">Dashboard</NavLink>}
            {user?.is_staff && <NavLink to="/staff">Staff</NavLink>}
            {platformOwner && <NavLink to="/admin">Admin</NavLink>}
          </nav>
          <div className="header-actions">
            {user ? (
              <>
                <CommunicationNav key={user.id} userId={user.id} />
                <ActionMenu className="profile-menu" triggerLabel="Profile menu" triggerContent={
                  <UserAvatar id={user.id} name={`${user.first_name} ${user.last_name}`} version={user.avatar_version} />
                }>
                  <NavLink to="/profile" aria-label="Your profile" title="Your profile">
                    <UserRound size={17} aria-hidden="true" /> Your profile
                  </NavLink>
                  <button type="button" onClick={handleLogout} disabled={signingOut}
                    aria-label={signingOut ? 'Logging out' : 'Log out'} title="Log out">
                    <LogOut size={17} aria-hidden="true" /> {signingOut ? 'Logging out…' : 'Log out'}
                  </button>
                </ActionMenu>
              </>
            ) : !loading && (
              <>
                <NavLink to="/login">Log in</NavLink>
                <NavLink className="button primary header-signup" to="/register">Sign up</NavLink>
              </>
            )}
            <button className="icon-button nav-toggle" ref={menuButton} type="button"
              aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-controls="main-navigation" aria-expanded={menuOpen}
              onClick={() => setMenuLocation(menuOpen ? null : location)}>
              {menuOpen ? <X size={21} aria-hidden="true" /> : <Menu size={21} aria-hidden="true" />}
            </button>
          </div>
        </div>
      </header>
      {logoutError && user && <p className="shell form-error logout-error" role="alert">We couldn’t log you out. Please try again.</p>}
      <main id="main" tabIndex={-1}>
        {signingOut && !user ? <p className="shell interior" role="status">Signing out…</p> : <Outlet />}
      </main>
      <footer className="site-footer">
        <div className="shell footer-inner">
          <div className="footer-identity">
            <Link className="brand" to="/"><span><Layers size={18} aria-hidden="true" /></span>SkillNest</Link>
            <p>A marketplace for jobs, freelance work and the teams behind them.</p>
          </div>
          <nav aria-label="Explore SkillNest">
            <strong>Explore</strong>
            <Link to="/jobs">Jobs</Link><Link to="/projects">Freelance projects</Link><Link to="/companies">Companies</Link>
          </nav>
          <nav aria-label="Account links">
            <strong>Your account</strong>
            {user ? (
              <><Link to={platformOwner ? '/admin' : '/dashboard'}>{platformOwner ? 'Admin portal' : 'Dashboard'}</Link><Link to="/profile">Profile</Link><Link to="/messages">Messages</Link></>
            ) : (
              <><Link to="/login">Log in</Link><Link to="/register">Create an account</Link></>
            )}
          </nav>
        </div>
      </footer>
    </>
  )
}
