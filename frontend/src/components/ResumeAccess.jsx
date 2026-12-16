import { useEffect, useRef, useState } from 'react'
import { fetchResume } from '../services/jobs'

export function ResumeAccess({ id }) {
  const [url, setUrl] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const request = useRef(null)
  const objectUrl = useRef(null)

  useEffect(() => () => {
    request.current?.abort()
    if (objectUrl.current) URL.revokeObjectURL(objectUrl.current)
  }, [])

  async function load() {
    setError('')
    setLoading(true)
    const controller = new AbortController()
    request.current = controller
    try {
      const file = await fetchResume(id, controller.signal)
      if (!controller.signal.aborted) {
        objectUrl.current = URL.createObjectURL(file)
        setUrl(objectUrl.current)
      }
    } catch (requestError) {
      if (!controller.signal.aborted) {
        setError(requestError.response?.status === 404
          ? 'This resume is unavailable.' : 'We couldn’t load this resume. Try again.')
      }
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  return (
    <>
      {url ? (
        <>
          <a className="button secondary" href={url} target="_blank" rel="noopener noreferrer">Open PDF (new tab)</a>
          <a className="button secondary" href={url} download="resume.pdf">Download resume</a>
        </>
      ) : (
        <button className="button secondary" type="button" disabled={loading} onClick={load}>
          {loading ? 'Loading resume…' : 'View resume'}
        </button>
      )}
      {error && <p className="form-error" role="alert">{error}</p>}
    </>
  )
}
