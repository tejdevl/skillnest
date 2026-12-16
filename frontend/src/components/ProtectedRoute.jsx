import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from '../context/AuthContext'
import { ErrorState, LoadingState } from './PageStatus'

export function ProtectedRoute({ role, staff = false, owner = false }) {
  const { user, loading, sessionError, retrySession } = useAuth()
  const location = useLocation()

  if (loading) return <section className="shell interior"><LoadingState subject="your session" /></section>
  if (user) {
    if ((role && user.role !== role) || (staff && !user.is_staff) || (owner && !(user.is_staff && user.is_superuser))) {
      return <Navigate to="/dashboard" replace />
    }
    return <Outlet />
  }
  if (sessionError) {
    return (
      <section className="shell interior">
        <ErrorState retry={retrySession}>We couldn’t check your session.</ErrorState>
      </section>
    )
  }
  return <Navigate to="/login" replace state={{ from: location }} />
}
