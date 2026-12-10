import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from '../context/AuthContext'

export function ProtectedRoute() {
  const { user, loading, sessionError, retrySession } = useAuth()
  const location = useLocation()

  if (loading) return <section className="shell interior"><p role="status">Checking your session…</p></section>
  if (user) return <Outlet />
  if (sessionError) {
    return (
      <section className="shell interior">
        <p role="alert">We couldn't check your session. Please try again.</p>
        <button className="button primary" type="button" onClick={retrySession}>Try again</button>
      </section>
    )
  }
  return <Navigate to="/login" replace state={{ from: location }} />
}
