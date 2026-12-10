import { createContext, useContext, useEffect, useState } from 'react'
import { api, refreshAccess, signIn, signOut, subscribeToSessionExpiry } from '../services/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sessionError, setSessionError] = useState(false)
  const [restoreAttempt, setRestoreAttempt] = useState(0)

  useEffect(() => subscribeToSessionExpiry(() => setUser(null)), [])

  useEffect(() => {
    let active = true

    async function restore() {
      try {
        const access = await refreshAccess()
        if (!access || !active) return
        const { data } = await api.get('auth/me/')
        if (active) setUser(data)
      } catch (error) {
        if (active && error.response?.status !== 401) setSessionError(true)
      } finally {
        if (active) setLoading(false)
      }
    }

    restore()
    return () => { active = false }
  }, [restoreAttempt])

  async function login(credentials) {
    const account = await signIn(credentials)
    setUser(account)
    setSessionError(false)
  }

  async function logout() {
    await signOut()
    setUser(null)
  }

  async function updateProfile(profile) {
    const { data } = await api.patch('auth/me/', profile)
    setUser((current) => current?.id === data.id ? data : current)
  }

  function retrySession() {
    setSessionError(false)
    setLoading(true)
    setRestoreAttempt((attempt) => attempt + 1)
  }

  return (
    <AuthContext.Provider value={{ user, loading, sessionError, retrySession, login, logout, updateProfile }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
