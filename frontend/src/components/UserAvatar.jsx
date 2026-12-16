import { useEffect, useState } from 'react'
import { api } from '../services/api'

function AvatarImage({ id, version }) {
  const [source, setSource] = useState('')

  useEffect(() => {
    const request = new AbortController()
    let objectUrl
    api.get(`auth/avatars/${id}/`, { params: { v: version }, responseType: 'blob', signal: request.signal })
      .then(({ data }) => {
        if (request.signal.aborted) return
        objectUrl = URL.createObjectURL(data)
        setSource(objectUrl)
      })
      .catch(() => {})
    return () => {
      request.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [id, version])

  return source && <img src={source} alt="" onError={() => setSource('')} />
}

export function UserAvatar({ id, name = '', version, className = '' }) {
  const initials = name.trim().split(/\s+/).filter(Boolean).slice(0, 2)
    .map((part) => [...part][0]).join('').toUpperCase()
  return (
    <span className={`user-avatar ${className}`} aria-hidden="true">
      {initials || 'S'}
      {id && version && <AvatarImage key={`${id}-${version}`} id={id} version={version} />}
    </span>
  )
}
