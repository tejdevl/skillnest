import axios from 'axios'

const options = {
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/',
  timeout: 10000,
  allowAbsoluteUrls: false,
}

export const api = axios.create(options)
const authApi = axios.create({ ...options, withCredentials: true })
let accessToken = null
let accountId = null
let sessionVersion = 0
let sessionQueue = Promise.resolve()
let pendingRefresh
let onSessionExpired

function runAuthOperation(operation) {
  // Keep cookie rotation and logout in order across requests and browser tabs.
  const run = () => navigator.locks ? navigator.locks.request('skillnest-auth', operation) : operation()
  const result = sessionQueue.then(run)
  sessionQueue = result.catch(() => {})
  return result
}

async function postWithCsrf(path, data) {
  const { data: csrf } = await authApi.get('auth/csrf/')
  return authApi.post(path, data, { headers: { 'X-CSRFToken': csrf.csrfToken } })
}

export function subscribeToSessionExpiry(listener) {
  onSessionExpired = listener
  return () => { onSessionExpired = undefined }
}

function clearAccess() {
  accessToken = null
  accountId = null
  sessionVersion += 1
}

export function signIn(credentials) {
  return runAuthOperation(async () => {
    const { data } = await postWithCsrf('auth/token/', credentials)
    sessionVersion += 1
    accessToken = data.access
    accountId = data.user.id
    return data.user
  })
}

export function signOut() {
  return runAuthOperation(async () => {
    await postWithCsrf('auth/logout/')
    clearAccess()
  })
}

export function refreshAccess() {
  if (!pendingRefresh) {
    const version = sessionVersion
    pendingRefresh = runAuthOperation(async () => {
      if (version !== sessionVersion) return accessToken
      try {
        const { data } = await postWithCsrf('auth/token/refresh/')
        // A shared cookie may have been replaced by another account in a different tab.
        if (accountId !== null && accountId !== data.user_id) {
          clearAccess()
          onSessionExpired?.()
          return null
        }
        accountId = data.user_id
        accessToken = data.access
        return accessToken
      } catch (error) {
        if (error.response?.status === 401) {
          clearAccess()
          onSessionExpired?.()
        }
        throw error
      }
    }).finally(() => { pendingRefresh = undefined })
  }
  return pendingRefresh
}

api.interceptors.request.use((config) => {
  config.sessionVersion = sessionVersion
  if (accessToken) config.headers.set('Authorization', `Bearer ${accessToken}`)
  return config
}, undefined, { synchronous: true })

api.interceptors.response.use(undefined, async (error) => {
  const { config, response } = error
  if (response?.status !== 401 || !config.headers.has('Authorization') ||
      config.retried || config.sessionVersion !== sessionVersion) {
    throw error
  }
  const version = sessionVersion
  if (config.headers.get('Authorization') === `Bearer ${accessToken}`) {
    await refreshAccess()
  }
  if (!accessToken || version !== sessionVersion) throw error
  config.retried = true
  return api(config)
})
